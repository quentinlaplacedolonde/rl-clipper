"""SubtrActorParser : .replay -> MatchData via subtr-actor-py.

Specs : « Analyse, notation et sélection > Extraction ». Nom d'import : `import subtr_actor`.

Source unique : `subtr_actor.get_replay_frames_data(path)` (lu dans le paquet 3.1.2), qui donne
toutes les frames du fichier avec leur numéro et leur temps, la balle et les voitures par frame,
et les événements (buts, touches, démos, passes). Les trajectoires sont gardées **aux frames
du fichier** (indice = numéro de frame) et non rééchantillonnées à 30 Hz : le jeu se positionne
par frame (spike, jour 2) et un replay a 19 à 22 frames/s variables.

`build_match` est pure (dict -> MatchData + trajectoires) pour être testée sans replay.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Literal

import numpy as np

from rlclipper.analysis.models import (
    AERIAL_Z,
    UU_PER_S_TO_KMH,
    DemoEvent,
    GoalEvent,
    MatchData,
    PlayerInfo,
    Touch,
    Vec3,
)
from rlclipper.analysis.tracks import Array, BallTrack, PlayerTracks
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.storage.workspace import ReplayCache

Frames = Mapping[str, Any]

KICKOFF_XY = 1.0  # balle posée au centre (uu) : coup d'envoi
KICKOFF_Z = 100.0
GOAL_SPEED_FRAMES = 3  # vitesse d'un but = max sur les 3 frames qui le précèdent


def player_id(remote_id: Mapping[str, Any]) -> str:
    """Identifiant stable « Plateforme:id » à partir du `remote_id` de subtr-actor.

    Formats observés : {"Epic": "..."}, {"Xbox": "..."}, {"PlayStation": {"online_id": ...}}.
    """
    if len(remote_id) != 1:
        return "Unknown:" + json.dumps(remote_id, sort_keys=True)
    platform, value = next(iter(remote_id.items()))
    if isinstance(value, Mapping):
        value = value.get("online_id", json.dumps(value, sort_keys=True))
    return f"{platform}:{value}"


def _vec(d: Mapping[str, Any] | None) -> tuple[float, float, float]:
    if not d:
        return (np.nan, np.nan, np.nan)
    return (float(d["x"]), float(d["y"]), float(d["z"]))


def _location(frame: Any) -> tuple[float, float, float]:
    """Position d'une frame de balle ou de voiture ; NaN pour une frame « Empty »."""
    if not isinstance(frame, Mapping) or "Data" not in frame:
        return (np.nan, np.nan, np.nan)
    return _vec(frame["Data"].get("rigid_body", {}).get("location"))


def _fill_gaps(pos: Array) -> Array:
    """Balle : une frame vide reprend la position connue la plus proche (avant, sinon après)."""
    out = pos.copy()
    ok = ~np.isnan(out[:, 0])
    if not ok.any():
        raise ClipperError(ErrorCode.REPLAY_PARSE, "aucune position de balle dans le replay")
    idx = np.where(ok, np.arange(len(out)), -1)
    np.maximum.accumulate(idx, out=idx)
    first = int(np.argmax(ok))
    idx[idx < 0] = first
    return out[idx]


def _headers(fd: Frames) -> dict[str, Any]:
    return {h[0]: h[1] for h in fd["meta"].get("all_headers", [])}


def _players(fd: Frames) -> tuple[list[PlayerInfo], list[str]]:
    """Joueurs de la fiche du replay, et ids des voitures dans l'ordre de frame_data.players."""
    infos: dict[str, PlayerInfo] = {}
    sides: tuple[tuple[Literal[0, 1], str], ...] = ((0, "team_zero"), (1, "team_one"))
    for side, key in sides:
        for p in fd["meta"].get(key, []):
            pid = player_id(p["remote_id"])
            infos[pid] = PlayerInfo(id=pid, name=p["name"], team=side, is_tracked=False)
    car_ids = [player_id(entry[0]) for entry in fd["frame_data"]["players"]]
    for i, pid in enumerate(car_ids):  # joueur présent dans les frames mais pas dans la fiche
        if pid not in infos:
            frames = fd["frame_data"]["players"][i][1]["frames"]
            data: Mapping[str, Any] = next(
                (f["Data"] for f in frames if isinstance(f, Mapping)), {}
            )
            team: Literal[0, 1] = 0 if data.get("is_team_0", True) else 1
            infos[pid] = PlayerInfo(
                id=pid, name=str(data.get("player_name", pid)), team=team, is_tracked=False
            )
    return list(infos.values()), car_ids


def _nearest_car(cars: PlayerTracks, frame: int, ball: Array, team_ids: set[str]) -> str | None:
    best, best_d = None, np.inf
    for j, pid in enumerate(cars.ids):
        if team_ids and pid not in team_ids:
            continue
        d = float(np.linalg.norm(cars.pos[frame, j] - ball))
        if d < best_d:  # NaN (voiture absente) n'est jamais plus petit
            best, best_d = pid, d
    return best


def _car_z(cars: PlayerTracks, frame: int, pid: str) -> float:
    if pid not in cars.ids:
        return float("nan")
    return float(cars.pos[frame, cars.ids.index(pid), 2])


def _touches(
    fd: Frames, ball: BallTrack, cars: PlayerTracks, team_of: Mapping[str, int]
) -> list[Touch]:
    out: list[Touch] = []
    n = len(ball.t)
    for ev in fd.get("touch_events", []):
        frame = int(ev["frame"])
        if not 0 <= frame < n:
            continue
        pos = ball.pos[frame]
        if ev.get("player"):
            pid: str | None = player_id(ev["player"])
        else:  # touche sans joueur : voiture la plus proche de l'équipe indiquée
            team = None if ev.get("team_is_team_0") is None else (0 if ev["team_is_team_0"] else 1)
            team_ids = {p for p, t in team_of.items() if t == team} if team is not None else set()
            pid = _nearest_car(cars, frame, pos, team_ids)
        if pid is None:
            continue
        speed = float(np.linalg.norm(ball.velocity_after(float(ball.t[frame]))))
        out.append(
            Touch(
                t=float(ball.t[frame]),
                frame=frame,
                player_id=pid,
                ball_pos=Vec3(x=float(pos[0]), y=float(pos[1]), z=float(pos[2])),
                ball_speed_kmh=round(speed * UU_PER_S_TO_KMH, 1),
                aerial=_car_z(cars, frame, pid) > AERIAL_Z,
            )
        )
    return out


def _is_overtime(ball: BallTrack, seconds_remaining: Array, frame: int) -> bool:
    """Prolongation : le coup d'envoi qui précède le but a eu lieu chrono à 0."""
    pos = ball.pos[: frame + 1]
    centred = (
        (np.abs(pos[:, 0]) < KICKOFF_XY)
        & (np.abs(pos[:, 1]) < KICKOFF_XY)
        & (pos[:, 2] < KICKOFF_Z)
    )
    kickoffs = np.flatnonzero(centred)
    return bool(len(kickoffs)) and seconds_remaining[kickoffs[-1]] == 0


def _goals(fd: Frames, ball: BallTrack, seconds_remaining: Array) -> list[GoalEvent]:
    assists = {
        (int(e["frame"]), bool(e["is_team_0"])): player_id(e["player"])
        for e in fd.get("player_stat_events", [])
        if e.get("kind") == "Assist" and e.get("player")
    }
    out: list[GoalEvent] = []
    for ev in sorted(fd.get("goal_events", []), key=lambda e: int(e["frame"])):
        frame = int(ev["frame"])
        team0 = bool(ev["scoring_team_is_team_0"])
        lo = max(frame - GOAL_SPEED_FRAMES, 0)
        speeds = np.linalg.norm(ball.vel[lo : max(frame, lo + 1)], axis=1)
        team: Literal[0, 1] = 0 if team0 else 1
        out.append(
            GoalEvent(
                t=float(ball.t[frame]),
                frame=frame,
                scorer_id=player_id(ev["player"]),
                assister_id=assists.get((frame, team0)),
                team=team,
                speed_kmh=round(float(np.nanmax(speeds)) * UU_PER_S_TO_KMH, 1),
                score_after=(int(ev["team_zero_score"]), int(ev["team_one_score"])),
                clock_s=float(seconds_remaining[frame]),
                overtime=_is_overtime(ball, seconds_remaining, frame),
            )
        )
    return out


def _demos(fd: Frames, t: Array) -> list[DemoEvent]:
    return [
        DemoEvent(
            t=float(t[int(d["frame"])]),
            frame=int(d["frame"]),
            attacker_id=player_id(d["attacker"]),
            victim_id=player_id(d["victim"]),
            aerial=_vec(d.get("attacker_location"))[2] > AERIAL_Z,
        )
        for d in fd.get("demolish_infos", [])
        if 0 <= int(d["frame"]) < len(t)
    ]


def build_match(
    fd: Frames, replay_sha256: str, parser: str, cache: ReplayCache
) -> tuple[MatchData, BallTrack, PlayerTracks]:
    """Normalise la sortie de get_replay_frames_data en MatchData et écrit les trajectoires."""
    meta_frames = fd["frame_data"]["metadata_frames"]
    if len(meta_frames) < 2:
        raise ClipperError(ErrorCode.REPLAY_PARSE, "replay sans frames exploitables")
    t = np.array([m["time"] for m in meta_frames], dtype=np.float64)
    seconds_remaining = np.array([m.get("seconds_remaining", 0) for m in meta_frames], float)

    ball_frames = fd["frame_data"]["ball_data"]["frames"]
    ball = BallTrack(t, _fill_gaps(np.array([_location(f) for f in ball_frames], np.float64)))

    players, car_ids = _players(fd)
    car_pos = np.full((len(t), len(car_ids), 3), np.nan)
    for j, entry in enumerate(fd["frame_data"]["players"]):
        car_pos[:, j] = [_location(f) for f in entry[1]["frames"]]
    cars = PlayerTracks(t, tuple(car_ids), car_pos)

    cache.path.mkdir(parents=True, exist_ok=True)
    ball.save(cache.ball)
    cars.save(cache.players)

    team_of = {p.id: p.team for p in players}
    headers = _headers(fd)
    match = MatchData(
        replay_sha256=replay_sha256,
        arena=str(headers.get("MapName", "")),
        duration_s=float(t[-1]),
        fps=round((len(t) - 1) / float(t[-1] - t[0]), 3),
        frame_count=len(t),
        players=players,
        goals=_goals(fd, ball, seconds_remaining),
        touches=_touches(fd, ball, cars, team_of),
        demos=_demos(fd, t),
        ball_track=str(cache.ball),
        players_track=str(cache.players),
        parser=parser,
    )
    return match, ball, cars


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class SubtrActorParser:
    """ReplayParser réel. `cache_for(sha256)` donne le dossier de cache du replay."""

    name = "subtr-actor"

    def __init__(self, cache_for: Callable[[str], ReplayCache]) -> None:
        self.cache_for = cache_for
        self.version = f"subtr-actor-py {importlib.metadata.version('subtr-actor-py')}"

    def parse(self, path: Path) -> MatchData:
        import subtr_actor  # import local : extension native chargée seulement si utilisée

        if not path.is_file():
            raise ClipperError(ErrorCode.REPLAY_PARSE, f"replay introuvable : {path.name}")
        sha = sha256_file(path)
        try:
            fd = subtr_actor.get_replay_frames_data(str(path))
        except Exception as exc:  # le paquet lève des exceptions Rust génériques
            raise ClipperError(
                ErrorCode.REPLAY_PARSE,
                f"lecture impossible de {path.name} : {exc}",
                hint="Replay corrompu ou d'une version du jeu non prise en charge.",
            ) from exc
        match, _, _ = build_match(fd, sha, self.version, self.cache_for(sha))
        return match


def mark_tracked(match: MatchData, name: str) -> MatchData:
    """Marque le joueur suivi (réglage F4) par son pseudo, sans tenir compte de la casse."""
    wanted = name.casefold().strip()
    if not any(p.name.casefold().strip() == wanted for p in match.players):
        raise ClipperError(
            ErrorCode.PLAYER_NOT_FOUND,
            f"joueur « {name} » absent du replay",
            hint="Choisis le joueur dans la liste.",
        )
    players = [
        p.model_copy(update={"is_tracked": p.name.casefold().strip() == wanted})
        for p in match.players
    ]
    return match.model_copy(update={"players": players})
