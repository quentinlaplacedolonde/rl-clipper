"""Chargement et validation de config.toml et scoring.yaml."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import get_args

import pytest

from rlclipper.config.settings import (
    DEFAULT_SCORING,
    ConfigError,
    KindName,
    Settings,
    expand_path,
    find_config,
    install_default_scoring,
    load_scoring,
    load_settings,
    save_settings,
    settings_to_toml,
)
from rlclipper.scoring.models import MomentKind

ROOT = Path(__file__).resolve().parents[2]


def test_example_config_equals_defaults() -> None:
    """config.example.toml et les valeurs par défaut du code ne divergent pas."""
    example = tomllib.loads((ROOT / "config.example.toml").read_text("utf-8"))
    assert load_settings(ROOT / "config.example.toml") == Settings()
    assert tomllib.loads(settings_to_toml(Settings())) == example


def test_missing_file_gives_defaults(tmp_path: Path) -> None:
    s = load_settings(tmp_path / "absent.toml")
    assert s.capture.recorder == "ffmpeg"
    assert s.general.port == 8765
    assert s.statsapi.url == "ws://127.0.0.1:49124"


def test_partial_file_keeps_other_defaults(tmp_path: Path) -> None:
    p = tmp_path / "config.toml"
    p.write_text('[edit]\nstyle = "hype"\n[obs]\npassword = "s3cret"\n', "utf-8")
    s = load_settings(p)
    assert s.edit.style == "hype"
    assert s.edit.target_s == 45
    assert s.obs.password.get_secret_value() == "s3cret"


def test_password_never_in_repr(tmp_path: Path) -> None:
    p = tmp_path / "config.toml"
    p.write_text('[obs]\npassword = "s3cret"\n', "utf-8")
    s = load_settings(p)
    assert "s3cret" not in repr(s)
    assert "s3cret" not in str(s.model_dump())


@pytest.mark.parametrize(
    "content",
    [
        '[capture]\nrecorder = "vlc"\n',
        "[edit]\ntarget_s = 90\n",
        "[general]\nport = 80\n",
        "[general]\nunknown = 1\n",
        "[nope]\nx = 1\n",
        "[general\n",
    ],
)
def test_invalid_config_raises(tmp_path: Path, content: str) -> None:
    p = tmp_path / "config.toml"
    p.write_text(content, "utf-8")
    with pytest.raises(ConfigError, match=r"config\.toml"):
        load_settings(p)


def test_env_variables_are_ignored(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GENERAL", '{"port": 9999}')
    monkeypatch.setenv("general", '{"port": 9999}')
    assert load_settings(tmp_path / "absent.toml").general.port == 8765


def test_save_roundtrip_is_atomic(tmp_path: Path) -> None:
    p = tmp_path / "sub" / "config.toml"
    s = Settings.model_validate({"obs": {"password": "pw"}, "ai": {"mode": "claude_code"}})
    save_settings(s, p)
    assert load_settings(p) == s
    assert not p.with_name("config.toml.tmp").exists()


def test_expand_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RLC_TEST_HOME", "/home/q")
    assert expand_path("%RLC_TEST_HOME%/Videos") == Path("/home/q/Videos")
    assert expand_path("%RLC_ABSENT_VAR%/x") == Path("%RLC_ABSENT_VAR%/x")


def test_find_config_prefers_cwd(tmp_path: Path) -> None:
    ws, cwd = tmp_path / "ws", tmp_path / "cwd"
    cwd.mkdir()
    assert find_config(ws, cwd) == ws / "config.toml"
    (cwd / "config.toml").write_text("", "utf-8")
    assert find_config(ws, cwd) == cwd / "config.toml"


# --- scoring.yaml ---


def test_kind_names_match_moment_kind() -> None:
    assert set(get_args(KindName)) == {k.value for k in MomentKind}


def test_default_scoring_loads() -> None:
    rules = load_scoring()
    assert rules.max_score == 100
    goal = rules.kinds["goal"]
    assert goal.base == 50
    assert goal.window.before == 4.0
    assert goal.bonus["aerial"].when == "ball_z > 300"
    assert rules.kinds["aerial"].bonus["chain"].per == "extra_aerial_touch"
    assert rules.kinds["assist"].window.anchor == "goal"
    assert rules.selection.max_moments == 6


def _write_scoring(tmp_path: Path, old: str, new: str) -> Path:
    text = DEFAULT_SCORING.read_text("utf-8")
    assert old in text
    p = tmp_path / "scoring.yaml"
    p.write_text(text.replace(old, new), "utf-8")
    return p


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('{points: 15, when: "ball_z > 300"}', "{points: 15}"),
        ('{points: 10, per: "extra_aerial_touch"}', '{points: 10, per: "x", when: "y"}'),
        ("min_moments: 3", "min_moments: 9"),
        ("version: 1", "version: 2"),
        ("  shot_saved:\n", "  shot_save:\n"),
    ],
)
def test_invalid_scoring_raises(tmp_path: Path, old: str, new: str) -> None:
    with pytest.raises(ConfigError, match=r"scoring\.yaml"):
        load_scoring(_write_scoring(tmp_path, old, new))


def test_install_default_scoring_never_overwrites(tmp_path: Path) -> None:
    dest = tmp_path / "scoring.yaml"
    install_default_scoring(dest)
    assert dest.read_bytes() == DEFAULT_SCORING.read_bytes()
    dest.write_text("perso", "utf-8")
    install_default_scoring(dest)
    assert dest.read_text("utf-8") == "perso"
