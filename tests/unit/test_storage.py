"""Storage : migrations SQLite, chemins du workspace, écriture atomique."""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from rlclipper.analysis.models import MatchData
from rlclipper.storage.db import MIGRATIONS_DIR, connect, migrate, migrations, schema_version
from rlclipper.storage.workspace import (
    Workspace,
    default_root,
    read_json,
    write_json_atomic,
)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(connect(tmp_path / "rlclipper.db")) as con:
        yield con


def tables(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_connect_creates_schema(db: sqlite3.Connection) -> None:
    assert tables(db) == {"replay", "job", "stage_run"}
    assert schema_version(db) == len(migrations())


def test_migrate_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "rlclipper.db"
    connect(path).close()
    with closing(connect(path)) as con:
        assert migrate(con) == 1
        assert tables(con) == {"replay", "job", "stage_run"}


def test_foreign_keys_enforced(db: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO job (id, replay_sha, created_at, stage, state, settings_json)"
            " VALUES ('j1', 'absent', '2026-12-12T10:00:00Z', 'analyze', 'pending', '{}')"
        )


def test_job_roundtrip(db: sqlite3.Connection) -> None:
    db.execute("INSERT INTO replay (sha256, path) VALUES ('abc', 'C:/Demos/x.replay')")
    db.execute(
        "INSERT INTO job (id, replay_sha, created_at, stage, state, settings_json)"
        " VALUES ('j1', 'abc', '2026-12-12T10:00:00Z', 'analyze', 'pending', '{}')"
    )
    db.commit()
    row = db.execute("SELECT * FROM job WHERE id = 'j1'").fetchone()
    assert row["replay_sha"] == "abc"
    assert row["output_path"] is None


def test_failed_migration_rolls_back(tmp_path: Path) -> None:
    mig = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS_DIR, mig)
    (mig / "002_broken.sql").write_text(
        "CREATE TABLE extra (x INTEGER);\nTHIS IS NOT SQL;\n", "utf-8"
    )
    with closing(sqlite3.connect(tmp_path / "x.db")) as con:
        with pytest.raises(sqlite3.Error):
            migrate(con, mig)
        assert schema_version(con) == 1
        assert "extra" not in tables(con)


def test_migrations_must_be_contiguous(tmp_path: Path) -> None:
    (tmp_path / "001_a.sql").write_text("", "utf-8")
    (tmp_path / "003_c.sql").write_text("", "utf-8")
    with pytest.raises(RuntimeError, match="numérotées"):
        migrations(tmp_path)


# --- workspace ---


def test_workspace_layout(tmp_path: Path) -> None:
    ws = Workspace(tmp_path / "RLClipper").ensure()
    for d in ("music", "cache", "jobs", "logs"):
        assert (ws.root / d).is_dir()
    assert ws.db == ws.root / "rlclipper.db"
    assert ws.agent_log == ws.root / "logs" / "agent.log.jsonl"
    job = ws.job("01JF0000000000000000000000")
    assert job.clip == ws.root / "jobs" / "01JF0000000000000000000000" / "clip.mp4"
    assert job.rush(2).name == "shot_02.mkv"
    assert ws.cache("ab" * 32).ball.name == "ball.npz"


@pytest.mark.parametrize("bad", ["", "..", "a/b", "a\\b", "C:x"])
def test_workspace_rejects_unsafe_ids(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError):
        Workspace(tmp_path).job(bad)


def test_default_root_uses_localappdata(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert default_root() == tmp_path / "RLClipper"


def test_write_json_atomic_model(tmp_path: Path) -> None:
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
        parser="test",
    )
    path = tmp_path / "cache" / "match.json"
    write_json_atomic(path, md)
    assert not path.with_name("match.json.tmp").exists()
    assert json.loads(path.read_text("utf-8"))["schema_version"] == 1
    assert read_json(path, MatchData) == md


def test_write_json_atomic_requires_schema_version(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="schema_version"):
        write_json_atomic(tmp_path / "x.json", {"a": 1})
    assert not (tmp_path / "x.json").exists()


def test_write_json_atomic_replaces(tmp_path: Path) -> None:
    path = tmp_path / "t.json"
    write_json_atomic(path, {"schema_version": 1, "v": "é"})
    write_json_atomic(path, {"schema_version": 1, "v": 2})
    assert json.loads(path.read_text("utf-8")) == {"schema_version": 1, "v": 2}


def test_reference_replays_are_ignored_by_git() -> None:
    """Les replays (pseudos d'autres joueurs) ne doivent jamais entrer dans le dépôt public."""
    import subprocess

    root = Path(__file__).resolve().parents[2]
    for rel in (
        "tests/fixtures/replays/x.replay",
        "tests/fixtures/replays/CHOIX.md",
        "tests/snapshot/__snapshots__/test_moments.ambr",
    ):
        res = subprocess.run(["git", "check-ignore", "-q", rel], cwd=root, check=False)
        assert res.returncode == 0, f"{rel} n'est pas ignoré par Git"
