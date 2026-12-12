"""Moments -> plans à filmer selon le style."""

from __future__ import annotations

from typing import Literal

import pytest

from rlclipper.scoring.models import Moment, MomentKind
from rlclipper.scoring.shots import build_shots


def m(mid: str, t_event: float, kind: str = "goal") -> Moment:
    return Moment(
        id=mid,
        kind=MomentKind(kind),
        t_event=t_event,
        t_start=t_event - 4,
        t_end=t_event + 2,
        score=50,
        label=mid,
        reasons=[],
        selected=True,
    )


SELECTION = [m("m03", 100), m("m01", 20, "save"), m("m02", 60), m("m04", 150, "demo")]


def build(
    style: Literal["clean", "hype"], selection: list[Moment] = SELECTION
) -> list[tuple[object, ...]]:
    shots = build_shots(
        selection, job_id="j1", replay_path="X.replay", style=style, focus_player="p1"
    ).shots
    return [(s.moment_id, s.seek_t, s.rec_start_t, s.rec_end_t, s.speed) for s in shots]


def test_clean_one_shot_per_moment() -> None:
    assert build("clean") == [
        ("m03", 95, 96, 102, 1.0),
        ("m01", 15, 16, 22, 1.0),
        ("m02", 55, 56, 62, 1.0),
        ("m04", 145, 146, 152, 1.0),
    ]


def test_hype_adds_slowmo_for_hook_and_last_goal() -> None:
    shots = build("hype")
    assert shots == [
        ("m03", 95, 96, 102, 1.0),
        ("m03", pytest.approx(98.25), 99.25, 100.75, 0.5),
        ("m01", 15, 16, 22, 1.0),
        ("m02", 55, 56, 62, 1.0),
        ("m02", pytest.approx(58.25), 59.25, 60.75, 0.5),
        ("m04", 145, 146, 152, 1.0),
    ]


def test_hype_hook_is_last_goal_gets_one_slowmo() -> None:
    shots = build("hype", [m("m01", 50), m("m02", 80, "save")])
    assert [(s[0], s[4]) for s in shots] == [("m01", 1.0), ("m01", 0.5), ("m02", 1.0)]


def test_shot_defaults_and_clamp() -> None:
    sl = build_shots(
        [m("m01", 0.3)], job_id="j1", replay_path="X.replay", style="hype", focus_player=None
    )
    assert sl.job_id == "j1" and sl.replay_path == "X.replay"
    assert all(s.pov == "player" and s.focus_player is None for s in sl.shots)
    assert min(s.seek_t for s in sl.shots) == 0.0
    assert min(s.rec_start_t for s in sl.shots) == 0.0


def test_empty_selection() -> None:
    assert build("hype", []) == []
