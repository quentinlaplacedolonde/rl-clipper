"""Spike du jalon 1 : la Stats API pilote-t-elle la lecture des replays avec EAC actif ?

Script autonome (non importé par l'agent). À lancer sur le PC Windows, Rocket League ouvert,
Stats API activée (PacketSendRate > 0 dans TAStatsAPI.ini, jeu relancé).

Usage :
    uv run python spike/spike_statsapi.py listen                     # jour 1 : journalise tout
    uv run python spike/spike_statsapi.py send LoadReplay '{"Path": "C:\\\\...\\\\X.replay"}'
    uv run python spike/spike_statsapi.py send SeekReplay '{"Frame": 4210}'
    uv run python spike/spike_statsapi.py send SetGameSpeed '{"Speed": 0.5}'

Chaque session écrit spike/traces/<horodatage>.jsonl : une ligne par message reçu ou envoyé,
avec l'horloge monotone (mono_ns). Ces traces servent ensuite aux tests de contrat.

Format des messages d'après la documentation officielle (voir docs/03, « Stats API (jeu) ») :
    entrant  {"Event": "<Nom>", "Data": {...}}
    sortant  {"Command": "<Nom>", "Data": {...}}
La Stats API ne renvoie pas d'accusé de réception : une commande est « confirmée » quand
UpdateState change en conséquence (frame qui saute, bReplay qui passe à true...).

TODO(spike) : jours 3-4 (ChangePOV, OBS, mesure offset/drift) à ajouter au fil du spike.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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
    trace = Trace()
    counts: dict[str, int] = {}
    print(f"Connexion à {URL} ... trace : {trace.path}")
    async with websockets.connect(URL) as ws:
        start = time.monotonic()
        async for raw in ws:
            msg = parse(raw)
            trace.write("in", msg)
            name = msg.get("Event", "?") if isinstance(msg, dict) else "?"
            counts[name] = counts.get(name, 0) + 1
            if name != "UpdateState":
                print(f"{name}: {json.dumps(msg, ensure_ascii=False)[:200]}")
            if seconds and time.monotonic() - start > seconds:
                break
    print("Événements reçus :", json.dumps(counts, indent=2))


async def send(command: str, data: dict[str, Any], watch_s: float) -> None:
    trace = Trace()
    async with websockets.connect(URL) as ws:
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_listen = sub.add_parser("listen")
    p_listen.add_argument("--seconds", type=float, default=None)
    p_send = sub.add_parser("send")
    p_send.add_argument("command")
    p_send.add_argument("data", nargs="?", default="{}")
    p_send.add_argument("--watch", type=float, default=5.0)
    args = ap.parse_args()
    if args.cmd == "listen":
        asyncio.run(listen(args.seconds))
    else:
        asyncio.run(send(args.command, json.loads(args.data), args.watch))


if __name__ == "__main__":
    main()
