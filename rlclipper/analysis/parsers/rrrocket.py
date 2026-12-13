"""RrrocketParser : parseur de repli via le binaire rrrocket (`rrrocket --network-parse`).

Specs : « Extraction », point 5 ; même MatchData que SubtrActorParser. Binaire optionnel
(MIT), téléchargé à part : chemin dans `[parser] rrrocket_path`.

rrrocket donne les données réseau brutes (frames, acteurs, attributs), lues sur la v0.11.9 :
- acteurs créés : `new_actors[].object_id` -> archétype (`Archetypes.Ball.*`, `Archetypes.Car.*`,
  `Archetypes.Teams.Team0/1`) ; positions : attribut `RigidBody` de
  `TAGame.RBActor_TA:ReplicatedRBState`, gardé tant qu'il ne change pas ;
- voiture -> joueur : `Engine.Pawn:PlayerReplicationInfo` (acteur PRI) ; PRI -> identifiant
  `Engine.PlayerReplicationInfo:UniqueId`, pseudo `PlayerName`, équipe `Team` ;
- touche : `TAGame.Ball_TA:HitTeamNum` (équipe seulement) -> voiture la plus proche de l'équipe ;
- démo : `TAGame.Car_TA:ReplicatedDemolishExtended` ;
- passe : hausse de `TAGame.PRI_TA:MatchAssists` dans les 20 frames qui suivent le but ;
- buts : en-tête `Goals` (frame, pseudo, équipe) ; chrono : `GameEvent_Soccar_TA:SecondsRemaining`.
Les attributs sont renvoyés à chaque image clé : seules les valeurs qui changent comptent.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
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
from rlclipper.analysis.parsers.subtr_actor import (
    GOAL_SPEED_FRAMES,
    fill_gaps,
    is_overtime,
    nearest_car,
    player_id,
    sha256_file,
)
from rlclipper.analysis.tracks import BallTrack, PlayerTracks
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.storage.workspace import ReplayCache

ASSIST_MAX_FRAMES = 20  # le compteur de passes monte 0 à 13 frames après le but (observé)

RB_STATE = "TAGame.RBActor_TA:ReplicatedRBState"
PAWN_PRI = "Engine.Pawn:PlayerReplicationInfo"
PRI_ID = "Engine.PlayerReplicationInfo:UniqueId"
PRI_NAME = "Engine.PlayerReplicationInfo:PlayerName"
PRI_TEAM = "Engine.PlayerReplicationInfo:Team"
HIT_TEAM = "TAGame.Ball_TA:HitTeamNum"
DEMOLISH = "TAGame.Car_TA:ReplicatedDemolishExtended"
ASSISTS = "TAGame.PRI_TA:MatchAssists"
SECONDS = "TAGame.GameEvent_Soccar_TA:SecondsRemaining"


@dataclass
class _Pri:
    remote_id: Mapping[str, Any] | None = None
    name: str = ""
    team_actor: int | None = None


@dataclass
class _State:
    """État des acteurs pendant le parcours des frames."""

    kind: dict[int, str] = field(default_factory=dict)  # acteur -> ball / car / team0 / team1
    location: dict[int, tuple[float, float, float]] = field(default_factory=dict)
    car_pri: dict[int, int] = field(default_factory=dict)
    pris: dict[int, _Pri] = field(default_factory=dict)
    assists: dict[int, int] = field(default_factory=dict)
    demos_seen: set[tuple[int, int, int]] = field(default_factory=set)
    teams: dict[int, str] = field(default_factory=dict)  # acteur équipe -> team0 / team1


def _kind(archetype: str) -> str | None:
    if archetype.startswith("Archetypes.Ball."):
        return "ball"
    if archetype.startswith("Archetypes.Car."):
        return "car"
    if archetype == "Archetypes.Teams.Team0":
        return "team0"
    if archetype == "Archetypes.Teams.Team1":
        return "team1"
    return None


def _xyz(loc: Mapping[str, Any] | None) -> tuple[float, float, float] | None:
    if not loc:
        return None
    return (float(loc["x"]), float(loc["y"]), float(loc["z"]))


def build_match_from_rrrocket(
    d: Mapping[str, Any], replay_sha256: str, parser: str, cache: ReplayCache
) -> tuple[MatchData, BallTrack, PlayerTracks]:
    """Normalise la sortie JSON de `rrrocket --network-parse` en MatchData et trajectoires."""
    objects: list[str] = d["objects"]
    frames = d.get("network_frames", {}).get("frames", [])
    if len(frames) < 2:
        raise ClipperError(ErrorCode.REPLAY_PARSE, "replay sans frames exploitables (rrrocket)")
    n = len(frames)
    t = np.array([f["time"] for f in frames], dtype=np.float64)
    ball_pos = np.full((n, 3), np.nan)
    pri_pos: dict[int, np.ndarray] = {}
    seconds = np.zeros(n)
    hits: list[tuple[int, int]] = []  # (frame, équipe)
    demos: list[tuple[int, int, int, float]] = []  # (frame, PRI attaquant, voiture victime, z)
    victim_pri: dict[tuple[int, int], int] = {}
    assist_events: list[tuple[int, int]] = []  # (frame, PRI)
    s = _State()
    secs = 0.0

    for i, f in enumerate(frames):
        for a in f.get("deleted_actors", []):
            s.kind.pop(a, None)
            s.location.pop(a, None)
            s.car_pri.pop(a, None)
        for a in f.get("new_actors", []):
            aid = int(a["actor_id"])
            for table in (s.kind, s.location, s.car_pri):
                table.pop(aid, None)  # identifiant d'acteur réutilisé
            kind = _kind(objects[a["object_id"]])
            if kind in ("team0", "team1"):
                s.teams[aid] = kind
            elif kind:
                s.kind[aid] = kind
                loc = _xyz((a.get("initial_trajectory") or {}).get("location"))
                if loc and kind in ("ball", "car"):
                    s.location[aid] = loc
        for u in f.get("updated_actors", []):
            aid, name, attr = int(u["actor_id"]), objects[u["object_id"]], u["attribute"]
            if name == RB_STATE:
                loc = _xyz(attr["RigidBody"].get("location"))
                if loc:
                    s.location[aid] = loc
            elif name == PAWN_PRI and attr["ActiveActor"]["active"]:
                s.car_pri[aid] = int(attr["ActiveActor"]["actor"])
            elif name == PRI_ID:
                s.pris.setdefault(aid, _Pri()).remote_id = attr["UniqueId"]["remote_id"]
            elif name == PRI_NAME:
                s.pris.setdefault(aid, _Pri()).name = str(attr["String"])
            elif name == PRI_TEAM and attr["ActiveActor"]["active"]:
                s.pris.setdefault(aid, _Pri()).team_actor = int(attr["ActiveActor"]["actor"])
            elif name == SECONDS:
                secs = float(attr["Int"])
            elif name == HIT_TEAM:
                hits.append((i, int(attr["Byte"])))
            elif name == ASSISTS:
                value = int(attr["Int"])
                if value > s.assists.get(aid, 0):
                    assist_events.append((i, aid))
                s.assists[aid] = value
            elif name == DEMOLISH:
                demo = attr["DemolishExtended"]
                key = (aid, int(demo["attacker_pri"]["actor"]), int(demo["victim"]["actor"]))
                if key not in s.demos_seen and demo["attacker_pri"]["active"]:
                    s.demos_seen.add(key)
                    victim = int(demo["victim"]["actor"])
                    attacker_car = int(demo["attacker"]["actor"])
                    z = s.location.get(attacker_car, (0.0, 0.0, 0.0))[2]
                    demos.append((i, key[1], victim, z))
                    if victim in s.car_pri:
                        victim_pri[(i, victim)] = s.car_pri[victim]
        seconds[i] = secs
        for aid, kind in s.kind.items():
            loc = s.location.get(aid)
            if loc is None:
                continue
            if kind == "ball":
                ball_pos[i] = loc
            elif kind == "car" and aid in s.car_pri:
                pri = s.car_pri[aid]
                pri_pos.setdefault(pri, np.full((n, 3), np.nan))[i] = loc

    return _assemble(
        d, t, ball_pos, pri_pos, seconds, hits, demos, victim_pri, assist_events, s,
        s.teams, replay_sha256, parser, cache,
    )  # fmt: skip


def _assemble(
    d: Mapping[str, Any],
    t: np.ndarray,
    ball_pos: np.ndarray,
    pri_pos: dict[int, np.ndarray],
    seconds: np.ndarray,
    hits: list[tuple[int, int]],
    demos: list[tuple[int, int, int, float]],
    victim_pri: dict[tuple[int, int], int],
    assist_events: list[tuple[int, int]],
    s: _State,
    team_of_actor: dict[int, str],
    replay_sha256: str,
    parser: str,
    cache: ReplayCache,
) -> tuple[MatchData, BallTrack, PlayerTracks]:
    # Joueurs : un PRI avec identifiant ; plusieurs PRI pour un même joueur (reconnexion)
    pri_to_id: dict[int, str] = {}
    infos: dict[str, PlayerInfo] = {}
    for pri, p in s.pris.items():
        if not p.remote_id:
            continue
        pid = player_id(p.remote_id)
        pri_to_id[pri] = pid
        side = team_of_actor.get(p.team_actor or -1)
        team: Literal[0, 1] = 1 if side == "team1" else 0
        if pid not in infos or (side and not infos[pid].name):
            infos[pid] = PlayerInfo(id=pid, name=p.name, team=team, is_tracked=False)
    by_name = {p.name: p.id for p in infos.values() if p.name}
    for pri, p in s.pris.items():  # PRI sans identifiant (reconnexion) : rattaché par pseudo
        if pri not in pri_to_id and p.name in by_name:
            pri_to_id[pri] = by_name[p.name]
    players = list(infos.values())
    ids = tuple(p.id for p in players)
    car_pos = np.full((len(t), len(ids), 3), np.nan)
    for pri, pos in pri_pos.items():
        if pri in pri_to_id:
            j = ids.index(pri_to_id[pri])
            known = ~np.isnan(pos[:, 0])
            car_pos[known, j] = pos[known]

    ball = BallTrack(t, fill_gaps(ball_pos))
    cars = PlayerTracks(t, ids, car_pos)
    cache.path.mkdir(parents=True, exist_ok=True)
    ball.save(cache.ball)
    cars.save(cache.players)

    team_of = {p.id: p.team for p in players}
    touches: list[Touch] = []
    for frame, hit_team in hits:
        pos = ball.pos[frame]
        team_ids = {p for p, tm in team_of.items() if tm == hit_team}
        toucher = nearest_car(cars, frame, pos, team_ids)
        if toucher is None:
            continue
        speed = float(np.linalg.norm(ball.velocity_after(float(t[frame]))))
        z = float(cars.pos[frame, ids.index(toucher), 2])
        touches.append(
            Touch(
                t=float(t[frame]),
                frame=frame,
                player_id=toucher,
                ball_pos=Vec3(x=float(pos[0]), y=float(pos[1]), z=float(pos[2])),
                ball_speed_kmh=round(speed * UU_PER_S_TO_KMH, 1),
                aerial=z > AERIAL_Z,
            )
        )

    props = d.get("properties", {})
    goals: list[GoalEvent] = []
    score = [0, 0]
    for g in sorted(props.get("Goals", []), key=lambda g: int(g["frame"])):
        frame = min(int(g["frame"]), len(t) - 1)
        team_g: Literal[0, 1] = 1 if int(g.get("PlayerTeam", 0)) == 1 else 0
        score[team_g] += 1
        scorer = by_name.get(str(g.get("PlayerName", "")), "")
        assister = next(
            (
                pri_to_id[pri]
                for fa, pri in assist_events
                if 0 <= fa - frame <= ASSIST_MAX_FRAMES
                and pri in pri_to_id
                and team_of.get(pri_to_id[pri]) == team_g
                and pri_to_id[pri] != scorer
            ),
            None,
        )
        lo = max(frame - GOAL_SPEED_FRAMES, 0)
        speeds = np.linalg.norm(ball.vel[lo : max(frame, lo + 1)], axis=1)
        goals.append(
            GoalEvent(
                t=float(t[frame]),
                frame=frame,
                scorer_id=scorer,
                assister_id=assister,
                team=team_g,
                speed_kmh=round(float(np.nanmax(speeds)) * UU_PER_S_TO_KMH, 1),
                score_after=(score[0], score[1]),
                clock_s=float(seconds[frame]),
                overtime=is_overtime(ball, seconds, frame),
            )
        )

    demo_events = [
        DemoEvent(
            t=float(t[frame]),
            frame=frame,
            attacker_id=pri_to_id[attacker],
            victim_id=pri_to_id[victim_pri[(frame, victim)]],
            aerial=z > AERIAL_Z,
        )
        for frame, attacker, victim, z in demos
        if attacker in pri_to_id and victim_pri.get((frame, victim)) in pri_to_id
    ]

    match = MatchData(
        replay_sha256=replay_sha256,
        arena=str(props.get("MapName", "")),
        duration_s=float(t[-1]),
        fps=round((len(t) - 1) / float(t[-1] - t[0]), 3),
        frame_count=len(t),
        players=players,
        goals=goals,
        touches=touches,
        demos=demo_events,
        ball_track=str(cache.ball),
        players_track=str(cache.players),
        parser=parser,
    )
    return match, ball, cars


class RrrocketParser:
    """ReplayParser de repli : lance `rrrocket --network-parse <replay>` et lit son JSON."""

    name = "rrrocket"

    def __init__(
        self, binary: Path, cache_for: Callable[[str], ReplayCache], timeout_s: float = 120
    ) -> None:
        self.binary = binary
        self.cache_for = cache_for
        self.timeout_s = timeout_s

    def parse(self, path: Path) -> MatchData:
        if not self.binary.is_file():
            raise ClipperError(
                ErrorCode.REPLAY_PARSE,
                f"rrrocket introuvable : {self.binary}",
                hint="Renseigne [parser] rrrocket_path dans config.toml.",
            )
        if not path.is_file():
            raise ClipperError(ErrorCode.REPLAY_PARSE, f"replay introuvable : {path.name}")
        try:
            out = subprocess.run(
                [str(self.binary), "--network-parse", str(path)],
                capture_output=True,
                timeout=self.timeout_s,
                check=True,
            )
            data = json.loads(out.stdout)
        except (subprocess.SubprocessError, json.JSONDecodeError, OSError) as exc:
            raise ClipperError(
                ErrorCode.REPLAY_PARSE,
                f"rrrocket n'a pas pu lire {path.name}",
                hint="Replay corrompu ou d'une version du jeu non prise en charge.",
            ) from exc
        sha = sha256_file(path)
        match, _, _ = build_match_from_rrrocket(data, sha, "rrrocket", self.cache_for(sha))
        return match
