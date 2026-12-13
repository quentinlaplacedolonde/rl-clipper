"""SubtrActorParser.build_match sur une sortie synthétique de get_replay_frames_data.

La structure imite celle lue dans subtr-actor-py 3.1.2 sur un vrai replay (13/12/2026).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from rlclipper.analysis.parsers.subtr_actor import (
    build_match,
    mark_tracked,
    player_id,
)
from rlclipper.analysis.tracks import BallTrack, PlayerTracks
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.storage.workspace import ReplayCache

BLUE = {"Epic": "aaa"}
BLUE2 = {"PlayStation": {"online_id": "123", "name": "x", "unknown1": [0]}}
ORANGE = {"Xbox": "999"}
N = 40
T0 = 15.0  # les temps d'un replay ne commencent pas à 0
DT = 0.05


def rb(x: float, y: float, z: float) -> dict[str, Any]:
    return {"Data": {"rigid_body": {"location": {"x": x, "y": y, "z": z}}}}


def make_fd(*, overtime: bool = False) -> dict[str, Any]:
    t = [T0 + i * DT for i in range(N)]
    secs = [0 if overtime else 120] * N
    ball: list[Any] = [rb(0, 0, 92.75)] * 5  # coup d'envoi
    ball += [rb(0, 100.0 * i, 93) for i in range(1, 31)]  # balle vers y > 0 à 2000 uu/s
    ball += ["Empty"] * 5  # trou de réplication
    blue = [rb(0, 100.0 * i - 50, 17) for i in range(N)]
    blue2 = [rb(-500, 0, 600)] * 20 + ["Empty"] * 20  # en l'air, puis démolie
    orange = [rb(800, 3000, 17)] * N
    return {
        "frame_data": {
            "ball_data": {"frames": ball},
            "players": [
                [BLUE, {"frames": blue}],
                [BLUE2, {"frames": blue2}],
                [ORANGE, {"frames": orange}],
            ],
            "metadata_frames": [
                {"time": ti, "seconds_remaining": s} for ti, s in zip(t, secs, strict=True)
            ],
        },
        "meta": {
            "team_zero": [
                {"remote_id": BLUE, "name": "Bleu Un"},
                {"remote_id": BLUE2, "name": "Bleu Deux"},
            ],
            "team_one": [{"remote_id": ORANGE, "name": "Orange"}],
            "all_headers": [["MapName", "Wasteland_GRS_P"], ["NumFrames", N]],
        },
        "touch_events": [
            {"frame": 10, "player": BLUE, "team_is_team_0": True},
            {"frame": 12, "player": None, "team_is_team_0": True},  # sans joueur
            {"frame": 15, "player": BLUE2, "team_is_team_0": True},
        ],
        "goal_events": [
            {
                "frame": 34,
                "scoring_team_is_team_0": True,
                "player": BLUE,
                "team_zero_score": 1,
                "team_one_score": 0,
            }
        ],
        "player_stat_events": [
            {"frame": 34, "kind": "Assist", "is_team_0": True, "player": BLUE2},
            {"frame": 20, "kind": "Shot", "is_team_0": True, "player": BLUE},
        ],
        "demolish_infos": [
            {
                "frame": 20,
                "attacker": ORANGE,
                "victim": BLUE2,
                "attacker_location": {"x": 0, "y": 0, "z": 450.0},
            }
        ],
    }


def build(tmp_path: Path, **kw: Any) -> tuple[Any, BallTrack, PlayerTracks, ReplayCache]:
    cache = ReplayCache(tmp_path / "cache" / "abc")
    match, ball, cars = build_match(make_fd(**kw), "abc", "subtr-actor-py test", cache)
    return match, ball, cars, cache


def test_player_ids() -> None:
    assert player_id(BLUE) == "Epic:aaa"
    assert player_id(BLUE2) == "PlayStation:123"
    assert player_id(ORANGE) == "Xbox:999"


def test_match_header_fields(tmp_path: Path) -> None:
    match, *_ = build(tmp_path)
    assert match.arena == "Wasteland_GRS_P"
    assert match.frame_count == N
    assert match.duration_s == pytest.approx(T0 + (N - 1) * DT)
    assert match.fps == pytest.approx(1 / DT)
    assert [(p.id, p.name, p.team, p.is_tracked) for p in match.players] == [
        ("Epic:aaa", "Bleu Un", 0, False),
        ("PlayStation:123", "Bleu Deux", 0, False),
        ("Xbox:999", "Orange", 1, False),
    ]


def test_tracks_keep_file_frames_and_are_saved(tmp_path: Path) -> None:
    _, ball, cars, cache = build(tmp_path)
    assert len(ball.t) == N and ball.t[0] == pytest.approx(T0)  # indice = numéro de frame
    assert np.isfinite(ball.pos).all()  # trou comblé par la dernière position connue
    assert ball.pos[-1, 1] == pytest.approx(3000)
    assert np.isnan(cars.pos[25, 1]).all()  # voiture démolie : NaN
    loaded = BallTrack.load(cache.ball)
    np.testing.assert_allclose(loaded.pos, ball.pos)
    assert PlayerTracks.load(cache.players).ids == ("Epic:aaa", "PlayStation:123", "Xbox:999")


def test_touches(tmp_path: Path) -> None:
    match, *_ = build(tmp_path)
    touches = match.touches
    assert [(x.frame, x.player_id) for x in touches] == [
        (10, "Epic:aaa"),
        (12, "Epic:aaa"),  # voiture bleue la plus proche de la balle
        (15, "PlayStation:123"),
    ]
    assert touches[0].t == pytest.approx(T0 + 10 * DT)
    assert touches[0].ball_pos.y == pytest.approx(600)
    assert touches[0].ball_speed_kmh == pytest.approx(2000 * 0.036, rel=0.01)
    assert [x.aerial for x in touches] == [False, False, True]


def test_goal(tmp_path: Path) -> None:
    (goal,) = build(tmp_path)[0].goals
    assert goal.frame == 34 and goal.t == pytest.approx(T0 + 34 * DT)
    assert (goal.scorer_id, goal.assister_id, goal.team) == ("Epic:aaa", "PlayStation:123", 0)
    assert goal.score_after == (1, 0)
    assert goal.speed_kmh == pytest.approx(72.0, rel=0.01)
    assert goal.clock_s == 120 and goal.overtime is False


def test_goal_in_overtime(tmp_path: Path) -> None:
    (goal,) = build(tmp_path, overtime=True)[0].goals
    assert goal.overtime is True


def test_demo(tmp_path: Path) -> None:
    (demo,) = build(tmp_path)[0].demos
    assert (demo.frame, demo.attacker_id, demo.victim_id, demo.aerial) == (
        20,
        "Xbox:999",
        "PlayStation:123",
        True,
    )


def test_no_frames_is_parse_error(tmp_path: Path) -> None:
    fd = make_fd()
    fd["frame_data"]["metadata_frames"] = []
    with pytest.raises(ClipperError) as e:
        build_match(fd, "abc", "p", ReplayCache(tmp_path))
    assert e.value.code is ErrorCode.REPLAY_PARSE


def test_mark_tracked(tmp_path: Path) -> None:
    match, *_ = build(tmp_path)
    marked = mark_tracked(match, "  bleu deux ")
    assert [p.is_tracked for p in marked.players] == [False, True, False]
    with pytest.raises(ClipperError) as e:
        mark_tracked(match, "Personne")
    assert e.value.code is ErrorCode.PLAYER_NOT_FOUND
