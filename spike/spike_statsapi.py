"""Spike du jalon 1 : la Stats API pilote-t-elle la lecture des replays avec EAC actif ?

Script autonome (non importé par l'agent). À lancer sur le PC Windows, Rocket League ouvert,
Stats API activée (PacketSendRate > 0 dans TAStatsAPI.ini, jeu relancé).

Usage :
    uv run python spike/spike_statsapi.py listen                     # jour 1 : journalise tout
    uv run python spike/spike_statsapi.py send LoadReplay '{"Path": "C:\\\\...\\\\X.replay"}'
    uv run python spike/spike_statsapi.py send SeekReplay '{"Frame": 4210}'
    uv run python spike/spike_statsapi.py send SetGameSpeed '{"Speed": 0.5}'
    uv run python spike/spike_statsapi.py record --frame 4210 --seconds 8   # jour 4 (ffmpeg)

Chaque session écrit spike/traces/<horodatage>.jsonl : une ligne par message reçu ou envoyé,
avec l'horloge monotone (mono_ns). Ces traces servent ensuite aux tests de contrat.

Format des messages d'après la documentation officielle (voir docs/03, « Stats API (jeu) ») :
    entrant  {"Event": "<Nom>", "Data": {...}}
    sortant  {"Command": "<Nom>", "Data": {...}}
La Stats API ne renvoie pas d'accusé de réception : une commande est « confirmée » quand
UpdateState change en conséquence (frame qui saute, bReplay qui passe à true...).

Jour 4 (`record`) : saute à --frame, lance ffmpeg ddagrab (enregistreur par défaut, voir
DECISIONS.md), associe chaque UpdateState à l'horloge monotone, arrête ffmpeg après --seconds,
puis ajuste horloge du replay = a * monotone + b. offset = temps du replay à la première frame
du fichier ; drift = écart max à la droite. Horloge : Game.Elapsed (temps du replay, observé au
jour 2 ; TimeSeconds est le chrono du match, en secondes entières).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import re
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import websockets

URL = "ws://127.0.0.1:49124"
TRACES = Path(__file__).parent / "traces"


class Trace:
    def __init__(self) -> None:
        TRACES.mkdir(exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        self.path = TRACES / f"{stamp}.jsonl"
        self.f = self.path.open("a", encoding="utf-8")

    def write(self, direction: str, payload: Any) -> None:
        line = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "mono_ns": time.perf_counter_ns(),
            "dir": direction,
            "msg": payload,
        }
        self.f.write(json.dumps(line, ensure_ascii=False) + "\n")
        self.f.flush()


def parse(raw: str | bytes) -> Any:
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"raw": raw if isinstance(raw, str) else raw.decode("utf-8", "replace")}


def game_field(msg: Any, key: str) -> Any:
    """Lit Data.Game.<key> dans un UpdateState, si présent (structure exacte à confirmer)."""
    if not isinstance(msg, dict) or msg.get("Event") != "UpdateState":
        return None
    data = msg.get("Data")
    if isinstance(data, str):  # le contenu de Data pourrait être une chaîne JSON : à vérifier
        data = parse(data)
    game = data.get("Game") if isinstance(data, dict) else None
    return game.get(key) if isinstance(game, dict) else None


async def listen(seconds: float | None) -> None:
    """Journalise tout jusqu'à Ctrl+C (ou --seconds), puis affiche le bilan par événement."""
    trace = Trace()
    counts: dict[str, int] = {}
    print(f"Connexion à {URL} ... trace : {trace.path}  (Ctrl+C pour arrêter)")
    start = time.monotonic()
    try:
        async with websockets.connect(URL, ping_interval=None, max_size=None) as ws:
            print("Connecté. Les événements autres que UpdateState s'affichent ici.")
            start = time.monotonic()
            while True:
                left = None if not seconds else seconds - (time.monotonic() - start)
                if left is not None and left <= 0:
                    break
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=left)
                except TimeoutError:
                    break
                msg = parse(raw)
                trace.write("in", msg)
                name = msg.get("Event", "?") if isinstance(msg, dict) else "?"
                counts[name] = counts.get(name, 0) + 1
                if counts[name] == 1 or name != "UpdateState":
                    print(f"{name}: {json.dumps(msg, ensure_ascii=False)[:300]}")
    except websockets.ConnectionClosed as e:
        print(f"Connexion fermée par le jeu : {e}")
    except OSError as e:
        print(f"Connexion impossible ({e}). Jeu lancé ? PacketSendRate > 0 ? Jeu relancé après ?")
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        elapsed = max(time.monotonic() - start, 1e-9)
        print(f"\nDurée : {elapsed:.0f} s. Événements reçus (nombre, par seconde) :")
        for name, n in sorted(counts.items(), key=lambda kv: -kv[1]):
            print(f"  {name:<20} {n:>7}  {n / elapsed:6.1f}/s")
        print(f"Trace : {trace.path}")


async def send(command: str, data: dict[str, Any], watch_s: float) -> None:
    trace = Trace()
    async with websockets.connect(URL, ping_interval=None, max_size=None) as ws:
        before = {"Frame": None, "bReplay": None}
        payload = {"Command": command, "Data": data}
        sent_ns = time.perf_counter_ns()
        await ws.send(json.dumps(payload))
        trace.write("out", payload)
        print(f"Envoyé {payload} ; observation de UpdateState pendant {watch_s} s")
        deadline = time.monotonic() + watch_s
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=deadline - time.monotonic())
            except TimeoutError:
                break
            msg = parse(raw)
            trace.write("in", msg)
            frame, replay = game_field(msg, "Frame"), game_field(msg, "bReplay")
            if frame is not None and (frame, replay) != (before["Frame"], before["bReplay"]):
                dt_ms = (time.perf_counter_ns() - sent_ns) / 1e6
                print(f"+{dt_ms:7.1f} ms  Frame={frame}  bReplay={replay}")
                before = {"Frame": frame, "bReplay": replay}
    print(f"Trace : {trace.path}")


def fit_clock(samples: list[tuple[float, float]], file_start_s: float) -> tuple[float, float]:
    """(monotone s, horloge replay s) -> (offset = replay à file_start_s, drift max en s)."""
    mono, replay = np.array(samples).T
    a, b = np.polyfit(mono, replay, 1)
    drift = float(np.max(np.abs(replay - (a * mono + b))))
    return float(a * file_start_s + b), drift


def ffmpeg_cmd(args: argparse.Namespace, out: Path) -> list[str]:
    cmd = [args.ffmpeg, "-hide_banner", "-y", "-progress", "pipe:1", "-stats_period", "0.05"]
    if args.grabber == "gdigrab":  # repli : capture GDI de la fenêtre du jeu
        cmd += ["-f", "gdigrab", "-framerate", str(args.fps), "-i", f"title={args.window}"]
    else:
        cmd += ["-f", "lavfi", "-i", f"ddagrab=output_idx=0:framerate={args.fps}"]
    # Son du jeu : périphérique dshow (liste : ffmpeg -list_devices true -f dshow -i x)
    if args.audio_device:
        cmd += ["-f", "dshow", "-i", f"audio={args.audio_device}"]
    quality = ["-crf", "18"] if args.encoder == "libx264" else ["-cq", "18"]
    return [*cmd, "-c:v", args.encoder, *quality, str(out)]


async def record(args: argparse.Namespace) -> None:
    trace = Trace()
    out = TRACES / f"{trace.path.stem}.mkv"
    samples: list[tuple[float, float]] = []
    first_frame_ns: list[int] = []
    jumped = False
    for left in range(int(args.delay), 0, -1):
        print(f"Mets Rocket League au premier plan... {left} s", flush=True)
        await asyncio.sleep(1)
    async with websockets.connect(URL, ping_interval=None, max_size=None) as ws:
        seek = {"Command": "SeekReplay", "Data": {"Frame": args.frame}}
        await ws.send(json.dumps(seek))
        trace.write("out", seek)
        deadline = time.monotonic() + 5  # saut confirmé quand Frame est juste après la cible
        while time.monotonic() < deadline:
            msg = parse(await asyncio.wait_for(ws.recv(), timeout=5))
            trace.write("in", msg)
            frame = game_field(msg, "Frame")
            if isinstance(frame, int) and args.frame <= frame <= args.frame + 90:
                break
        # Popen volontaire : stdout lu dans un thread, on mesure l'instant de la 1re frame.
        proc = subprocess.Popen(  # noqa: ASYNC220
            ffmpeg_cmd(args, out), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        )
        launch_ns = time.perf_counter_ns()
        trace.write("ffmpeg", {"launch_mono_ns": launch_ns, "cmd": proc.args})

        def watch_progress() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                m = re.match(r"frame=(\d+)", line)
                if m and int(m.group(1)) >= 1 and not first_frame_ns:
                    first_frame_ns.append(time.perf_counter_ns())

        threading.Thread(target=watch_progress, daemon=True).start()
        deadline = time.monotonic() + args.seconds
        while time.monotonic() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=deadline - time.monotonic())
            except TimeoutError:
                break
            now_ns = time.perf_counter_ns()
            msg = parse(raw)
            trace.write("in", msg)
            clock = game_field(msg, args.clock)
            if isinstance(clock, int | float):
                sample = (now_ns / 1e9, float(clock) / (args.replay_fps or 1.0))
                # Arrêt de la mesure au premier saut d'horloge (ralenti de but, fin du replay)
                gap = (sample[1] - samples[-1][1]) - (sample[0] - samples[-1][0]) if samples else 0
                if abs(gap) > 0.5:
                    jumped = True
                # Après un saut, le replay cale ~0,4 s puis rattrape : hors ajustement
                if not jumped and now_ns - launch_ns > args.settle * 1e9:
                    samples.append(sample)
        assert proc.stdin is not None
        proc.stdin.write("q")
        proc.stdin.close()
        proc.wait(timeout=15)
    if len(samples) < 2 or not first_frame_ns:
        print(f"Mesure impossible : {len(samples)} UpdateState avec {args.clock}, ffmpeg muet.")
        return
    offset, drift = fit_clock(samples, first_frame_ns[0] / 1e9)
    offset_launch, _ = fit_clock(samples, launch_ns / 1e9)
    result = {
        "file": str(out),
        "size_mb": round(out.stat().st_size / 1e6, 1) if out.exists() else None,
        "updates": len(samples),
        "replay_t_at_first_frame": round(offset, 3),
        "replay_t_at_launch": round(offset_launch, 3),
        "first_frame_after_launch_ms": round((first_frame_ns[0] - launch_ns) / 1e6, 1),
        "drift_s": round(drift, 4),
    }
    trace.write("result", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print("À vérifier à l'œil : l'instant du replay visible sur la 1re image du .mkv.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_listen = sub.add_parser("listen")
    p_listen.add_argument("--seconds", type=float, default=None)
    p_send = sub.add_parser("send")
    p_send.add_argument("command")
    p_send.add_argument("data", nargs="?", default="{}")
    p_send.add_argument("--watch", type=float, default=5.0)
    p_rec = sub.add_parser("record")
    p_rec.add_argument("--frame", type=int, required=True, help="frame de départ (SeekReplay)")
    p_rec.add_argument("--seconds", type=float, default=8.0)
    p_rec.add_argument("--delay", type=float, default=0, help="compte à rebours avant le saut")
    p_rec.add_argument("--clock", default="Elapsed", help="champ de Game (Elapsed = temps replay)")
    p_rec.add_argument("--replay-fps", type=float, default=None, help="si --clock Frame")
    p_rec.add_argument("--ffmpeg", default="ffmpeg")
    p_rec.add_argument("--encoder", default="h264_nvenc", help="h264_amf, h264_qsv, libx264")
    p_rec.add_argument("--fps", type=int, default=60)
    p_rec.add_argument("--grabber", choices=["ddagrab", "gdigrab"], default="ddagrab")
    p_rec.add_argument("--window", default="Rocket League (64-bit, DX11, Cooked)")
    p_rec.add_argument("--settle", type=float, default=0.5, help="s ignorées après le saut")
    p_rec.add_argument("--audio-device", default=None, help="périphérique dshow (son du jeu)")
    args = ap.parse_args()
    if args.cmd == "listen":
        with contextlib.suppress(KeyboardInterrupt):
            asyncio.run(listen(args.seconds))
    elif args.cmd == "record":
        asyncio.run(record(args))
    else:
        asyncio.run(send(args.command, json.loads(args.data), args.watch))


if __name__ == "__main__":
    main()
