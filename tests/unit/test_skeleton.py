"""Tests de départ : vérifient que le squelette est cohérent avec les specs.

À compléter puis remplacer par les vrais tests au fil de la ROADMAP.
"""

import sqlite3
from pathlib import Path

import yaml

from rlclipper.analysis.models import MatchData
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.scoring.models import Moment, MomentKind, Shot

ROOT = Path(__file__).resolve().parents[2]


def test_default_scoring_yaml_matches_spec() -> None:
    data = yaml.safe_load((ROOT / "rlclipper/config/defaults/scoring.yaml").read_text("utf-8"))
    assert data["max_score"] == 100
    assert set(data["kinds"]) == {k.value for k in MomentKind}
    assert data["kinds"]["goal"]["base"] == 50
    assert data["selection"] == {"min_moments": 3, "max_moments": 6, "max_total_s": 55}


def test_initial_migration_creates_tables() -> None:
    sql = (ROOT / "rlclipper/storage/migrations/001_init.sql").read_text("utf-8")
    con = sqlite3.connect(":memory:")
    con.executescript(sql)
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"replay", "job", "stage_run"}


def test_moment_duration() -> None:
    m = Moment(
        id="m01",
        kind=MomentKind.GOAL,
        t_event=52.0,
        t_start=48.0,
        t_end=54.0,
        score=92,
        label="But aérien · 118 km/h",
        reasons=["base:50"],
        selected=True,
    )
    assert m.duration == 6.0


def test_shot_default_speed() -> None:
    s = Shot(
        moment_id="m01",
        seek_t=47.0,
        rec_start_t=48.0,
        rec_end_t=54.0,
        pov="ballcam",
        focus_player=None,
    )
    assert s.speed == 1.0


def test_match_data_schema_version() -> None:
    md = MatchData(
        replay_sha256="0" * 64,
        arena="Stadium_P",
        duration_s=300.0,
        fps=30.0,
        frame_count=9000,
        players=[],
        goals=[],
        touches=[],
        demos=[],
        ball_track="ball.npz",
        players_track="players.npz",
        parser="subtr-actor-py 3.1.2",
    )
    assert md.model_dump()["schema_version"] == 1


def test_clipper_error_response() -> None:
    err = ClipperError(ErrorCode.OBS_UNREACHABLE, "OBS est fermé", "Lance OBS ou passe en ffmpeg")
    assert err.to_response() == {
        "error": {
            "code": "E_OBS_UNREACHABLE",
            "message": "OBS est fermé",
            "hint": "Lance OBS ou passe en ffmpeg",
        }
    }
