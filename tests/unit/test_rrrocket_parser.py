"""RrrocketParser : JSON synthétique au format de `rrrocket --network-parse` (v0.11.9)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from rlclipper.analysis.parsers.rrrocket import RrrocketParser, build_match_from_rrrocket
from rlclipper.analysis.tracks import PlayerTracks
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.storage.workspace import ReplayCache

OBJECTS = [
    "Archetypes.Ball.Ball_Default",  # 0
    "Archetypes.Car.Car_Default",  # 1
    "Archetypes.Teams.Team0",  # 2
    "Archetypes.Teams.Team1",  # 3
    "TAGame.Default__PRI_TA",  # 4
    "TAGame.RBActor_TA:ReplicatedRBState",  # 5
    "Engine.Pawn:PlayerReplicationInfo",  # 6
    "Engine.PlayerReplicationInfo:UniqueId",  # 7
    "Engine.PlayerReplicationInfo:PlayerName",  # 8
    "Engine.PlayerReplicationInfo:Team",  # 9
    "TAGame.Ball_TA:HitTeamNum",  # 10
    "TAGame.Car_TA:ReplicatedDemolishExtended",  # 11
    "TAGame.PRI_TA:MatchAssists",  # 12
    "TAGame.GameEvent_Soccar_TA:SecondsRemaining",  # 13
]
BALL, CAR_A, CAR_B, TEAM0, TEAM1, PRI_A, PRI_B, PRI_A2 = 1, 2, 3, 4, 5, 6, 7, 8
N = 30
DT = 0.05


def new(actor: int, obj: int, loc: dict[str, float] | None = None) -> dict[str, Any]:
    return {"actor_id": actor, "object_id": obj, "initial_trajectory": {"location": loc}}


def upd(actor: int, obj: int, attribute: dict[str, Any]) -> dict[str, Any]:
    return {"actor_id": actor, "object_id": obj, "attribute": attribute}


def rb(x: float, y: float, z: float) -> dict[str, Any]:
    return {"RigidBody": {"location": {"x": x, "y": y, "z": z}}}


def active(actor: int) -> dict[str, Any]:
    return {"ActiveActor": {"active": True, "actor": actor}}


def pri(actor: int, remote: dict[str, Any], name: str, team: int) -> list[dict[str, Any]]:
    return [
        upd(actor, 7, {"UniqueId": {"remote_id": remote}}),
        upd(actor, 8, {"String": name}),
        upd(actor, 9, active(team)),
    ]


def make() -> dict[str, Any]:
    frames: list[dict[str, Any]] = [
        {"time": 10.0 + i * DT, "new_actors": [], "deleted_actors": [], "updated_actors": []}
        for i in range(N)
    ]
    f0 = frames[0]
    f0["new_actors"] = [
        new(TEAM0, 2),
        new(TEAM1, 3),
        new(PRI_A, 4),
        new(PRI_B, 4),
        new(BALL, 0, {"x": 0, "y": 0, "z": 93}),
        new(CAR_A, 1, {"x": 0, "y": -1000, "z": 17}),
        new(CAR_B, 1, {"x": 0, "y": 3000, "z": 17}),
    ]
    f0["updated_actors"] = [
        *pri(PRI_A, {"Epic": "aaa"}, "Alice", TEAM0),
        *pri(PRI_B, {"Xbox": "bbb"}, "Bob", TEAM1),
        upd(CAR_A, 6, active(PRI_A)),
        upd(CAR_B, 6, active(PRI_B)),
        upd(1, 13, {"Int": 200}),
    ]
    for i in range(1, 21):  # balle vers y > 0 à 2000 uu/s, voiture A derrière
        frames[i]["updated_actors"] += [
            upd(BALL, 5, rb(0, 100.0 * i, 93)),
            upd(CAR_A, 5, rb(0, 100.0 * i - 60, 17 if i < 8 else 400)),
        ]
    frames[5]["updated_actors"].append(upd(BALL, 10, {"Byte": 0}))  # touche bleue
    frames[10]["updated_actors"].append(upd(BALL, 10, {"Byte": 0}))  # voiture A en l'air
    demo = {
        "DemolishExtended": {
            "attacker_pri": {"active": True, "actor": PRI_B},
            "attacker": {"active": True, "actor": CAR_B},
            "victim": {"active": True, "actor": CAR_A},
        }
    }
    frames[22]["updated_actors"].append(upd(CAR_A, 11, demo))
    frames[24]["updated_actors"].append(upd(CAR_A, 11, demo))  # renvoi d'image clé : ignoré
    frames[23]["deleted_actors"] = [CAR_A]
    # 2e PRI d'Alice sans identifiant (reconnexion), qui fait la passe sur le but de Bob
    frames[25]["new_actors"] = [new(PRI_A2, 4)]
    frames[25]["updated_actors"] = [upd(PRI_A2, 8, {"String": "Alice"})]
    frames[27]["updated_actors"] = [upd(PRI_A2, 12, {"Int": 1})]
    return {
        "objects": OBJECTS,
        "properties": {
            "MapName": "Arene",
            "Goals": [
                {"frame": 18, "PlayerName": "Alice", "PlayerTeam": 0},
                {"frame": 26, "PlayerName": "Bob", "PlayerTeam": 1},
            ],
        },
        "network_frames": {"frames": frames},
    }


def build(tmp_path: Path) -> Any:
    return build_match_from_rrrocket(make(), "abc", "rrrocket", ReplayCache(tmp_path / "c"))


def test_players_and_tracks(tmp_path: Path) -> None:
    match, ball, cars = build(tmp_path)
    assert match.arena == "Arene" and match.frame_count == N and match.parser == "rrrocket"
    assert [(p.id, p.name, p.team) for p in match.players] == [
        ("Epic:aaa", "Alice", 0),
        ("Xbox:bbb", "Bob", 1),
    ]
    assert ball.pos[20, 1] == pytest.approx(2000)
    assert ball.pos[29, 1] == pytest.approx(2000)  # position gardée sans mise à jour
    assert cars.pos[0, 0, 1] == pytest.approx(-1000)  # position initiale de l'acteur
    assert np.isnan(cars.pos[23:, 0]).all()  # voiture supprimée
    assert PlayerTracks.load(Path(match.players_track)).ids == ("Epic:aaa", "Xbox:bbb")


def test_touches(tmp_path: Path) -> None:
    match, *_ = build(tmp_path)
    assert [(t.frame, t.player_id, t.aerial) for t in match.touches] == [
        (5, "Epic:aaa", False),
        (10, "Epic:aaa", True),
    ]
    assert match.touches[0].ball_speed_kmh == pytest.approx(72.0, rel=0.01)


def test_goals_assists_and_clock(tmp_path: Path) -> None:
    match, *_ = build(tmp_path)
    first, second = match.goals
    assert (first.frame, first.scorer_id, first.team, first.score_after) == (
        18,
        "Epic:aaa",
        0,
        (1, 0),
    )
    assert first.assister_id is None and first.clock_s == 200 and not first.overtime
    assert (second.scorer_id, second.score_after) == ("Xbox:bbb", (1, 1))
    assert second.assister_id is None  # passe d'une autre équipe : ignorée


def test_demo_deduplicated(tmp_path: Path) -> None:
    match, *_ = build(tmp_path)
    assert [(d.frame, d.attacker_id, d.victim_id) for d in match.demos] == [
        (22, "Xbox:bbb", "Epic:aaa")
    ]


def test_assist_from_pri_matched_by_name(tmp_path: Path) -> None:
    d = make()
    d["properties"]["Goals"][1] = {"frame": 26, "PlayerName": "Alice", "PlayerTeam": 0}
    match, *_ = build_match_from_rrrocket(d, "abc", "rrrocket", ReplayCache(tmp_path / "c"))
    assert match.goals[1].assister_id is None  # buteuse = passeuse : pas de passe
    d["properties"]["Goals"].insert(1, {"frame": 25, "PlayerName": "Alice", "PlayerTeam": 0})
    d["properties"]["Goals"][2] = {"frame": 26, "PlayerName": "Bob", "PlayerTeam": 0}
    match, *_ = build_match_from_rrrocket(d, "abc", "rrrocket", ReplayCache(tmp_path / "c"))
    assert match.goals[2].assister_id == "Epic:aaa"


def test_missing_binary(tmp_path: Path) -> None:
    parser = RrrocketParser(tmp_path / "absent.exe", lambda sha: ReplayCache(tmp_path / sha))
    with pytest.raises(ClipperError) as e:
        parser.parse(tmp_path / "x.replay")
    assert e.value.code is ErrorCode.REPLAY_PARSE
