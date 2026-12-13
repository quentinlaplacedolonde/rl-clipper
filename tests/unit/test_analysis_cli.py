"""CLI de débogage `python -m rlclipper.analysis` : rendu texte et exécution."""

from __future__ import annotations

from pathlib import Path

import pytest

from rlclipper.analysis.__main__ import clock, main, render_report
from rlclipper.analysis.models import DemoEvent, GoalEvent, MatchData, PlayerInfo
from rlclipper.analysis.parsers.subtr_actor import SubtrActorParser
from rlclipper.scoring.models import Moment, MomentKind
from rlclipper.storage.workspace import Workspace


def match() -> MatchData:
    return MatchData(
        replay_sha256="abc",
        arena="Arene",
        duration_s=455.4,
        fps=18.9,
        frame_count=8305,
        players=[
            PlayerInfo(id="Epic:a", name="Alice", team=0, is_tracked=True),
            PlayerInfo(id="Xbox:b", name="Bob", team=1, is_tracked=False),
        ],
        goals=[
            GoalEvent(
                t=138.1,
                frame=2672,
                scorer_id="Epic:a",
                assister_id=None,
                team=0,
                speed_kmh=101.6,
                score_after=(1, 0),
                clock_s=0,
                overtime=True,
            )
        ],
        touches=[],
        demos=[
            DemoEvent(t=27.7, frame=268, attacker_id="Xbox:b", victim_id="Epic:a", aerial=False)
        ],
        ball_track="ball.npz",
        players_track="players.npz",
        parser="subtr-actor-py 3.1.2",
    )


def moment(mid: str, score: int, selected: bool) -> Moment:
    return Moment(
        id=mid,
        kind=MomentKind.GOAL,
        t_event=138.1,
        t_start=134.1,
        t_end=140.1,
        score=score,
        label="But · 102 km/h",
        reasons=["base:50", "fast_shot:+10"],
        selected=selected,
    )


@pytest.fixture(autouse=True)
def temp_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """La CLI écrit son cache dans un dossier temporaire, pas dans %LOCALAPPDATA%."""
    monkeypatch.setattr("rlclipper.analysis.__main__.default_root", lambda: tmp_path / "ws")


def test_clock() -> None:
    assert clock(138.1) == "2:18.1"
    assert clock(5.04) == "0:05.0"
    assert clock(-1) == "0:00.0"


def test_render_report() -> None:
    text = render_report(match(), [moment("m01", 60, True), moment("m02", 20, False)], "x.replay")
    lines = text.splitlines()
    assert lines[0].startswith("Replay : x.replay · Arene · 7:35.4 · 8305 frames (18.9 i/s)")
    assert "Équipe 0 : Alice *" in lines
    assert "Équipe 1 : Bob" in lines
    frise = lines[lines.index("Frise :") + 1 : lines.index("Frise :") + 3]
    assert frise[0].strip() == "0:27.7  DÉMO  Bob → Alice"  # ordre chronologique
    assert frise[1].strip() == "2:18.1  BUT   1-0  Alice · 102 km/h · prolongation"
    assert "Moments de Alice (2, ★ = retenu) :" in lines
    assert lines[-2].startswith("  ★ m01  60  2:14.1–2:20.1  But · 102 km/h")
    assert lines[-1].startswith("    m02  20")


def test_render_report_empty() -> None:
    m = match().model_copy(update={"goals": [], "demos": []})
    text = render_report(m, [], "x.replay")
    assert "  (rien)" in text and "  (aucun)" in text


def test_main_on_reference_replay(
    reference_replays: list[Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    replay = reference_replays[0]
    name = SubtrActorParser(Workspace(tmp_path).ensure().cache).parse(replay).players[0].name
    assert main([str(replay), "--player", name]) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"Replay : {replay.name}")
    assert "Moments de " in out


def test_main_unknown_player(
    reference_replays: list[Path], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(reference_replays[0]), "--player", "Personne-0000"]) == 1
    assert "E_PLAYER_NOT_FOUND" in capsys.readouterr().err
