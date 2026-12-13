"""Faits observés au spike, vérifiés sur les traces réelles anonymisées.

Les traces viennent de `spike/traces/` (hors de Git) via `spike/anonymize_trace.py`.
Ces tests fixent le format que le client Stats API réel devra lire.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import connect

from rlclipper.capture.statsapi_constants import EVENT_DATA_IS_JSON_STRING, SEEK_SETTLE_S
from tests.fakes.fake_statsapi import FakeStatsApi

TRACES = Path(__file__).parents[1] / "fixtures" / "statsapi_traces"
ALL_TRACES = sorted(TRACES.glob("*.jsonl"))


def records(name: str) -> list[dict[str, Any]]:
    lines = (TRACES / name).read_text("utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def data(msg: dict[str, Any]) -> dict[str, Any]:
    raw = msg.get("Data", {})
    decoded = json.loads(raw) if isinstance(raw, str) else raw
    assert isinstance(decoded, dict)
    return decoded


def updates(recs: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    return [
        (r["mono_ns"], data(r["msg"])["Game"])
        for r in recs
        if r["dir"] == "in" and r["msg"].get("Event") == "UpdateState"
    ]


def first_out(recs: list[dict[str, Any]], command: str) -> dict[str, Any]:
    return next(r for r in recs if r["dir"] == "out" and r["msg"]["Command"] == command)


def test_traces_present() -> None:
    assert {p.name for p in ALL_TRACES} >= {
        "load_replay.jsonl",
        "change_pov.jsonl",
        "seek_record_goal.jsonl",
    }


@pytest.mark.parametrize("path", ALL_TRACES, ids=lambda p: p.name)
def test_traces_are_anonymized(path: Path) -> None:
    text = path.read_text("utf-8")
    assert not re.search(r"[A-Za-z]:[\\/]+Users", text), "chemin local"
    names = re.findall(r'\\?"(?:Name|PlayerName)\\?": *\\?"([^"\\]*)', text)
    assert names, "aucun pseudo trouvé : le motif ne correspond plus au format"
    assert all(re.fullmatch(r"(Joueur|Equipe)\d+", n) for n in names), set(names)
    ids = re.findall(r'\\?"PrimaryId\\?": *\\?"([^"\\]*)', text)
    assert all(re.fullmatch(r"Epic\|anon\d+\|0", i) for i in ids if i), set(ids)


@pytest.mark.parametrize("path", ALL_TRACES, ids=lambda p: p.name)
def test_incoming_data_is_a_json_string(path: Path) -> None:
    recs = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    incoming = [r["msg"] for r in recs if r["dir"] == "in" and "Data" in r["msg"]]
    assert incoming
    assert all(isinstance(m["Data"], str) for m in incoming) is EVENT_DATA_IS_JSON_STRING


def test_load_replay_then_replay_mode() -> None:
    recs = records("load_replay.jsonl")
    load = first_out(recs, "LoadReplay")
    assert "\\" not in load["msg"]["Data"]["Path"]  # barres obliques seulement
    events = [r["msg"].get("Event") for r in recs if r["dir"] == "in"]
    assert "ReplayCreated" in events
    after = [g for ns, g in updates(recs) if ns > load["mono_ns"]]
    assert after and after[-1]["bReplay"] is True
    frames = [g["Frame"] for g in after if g["bReplay"]]
    assert frames == sorted(frames)  # lecture continue après le chargement


def test_change_pov_focus_is_shortcut() -> None:
    recs = records("change_pov.jsonl")
    cmd = first_out(recs, "ChangePOV")
    focus = cmd["msg"]["Data"]["Focus"]
    assert isinstance(focus, int)
    after = [g for ns, g in updates(recs) if ns > cmd["mono_ns"]]
    targets = [g.get("Target", {}).get("Shortcut") for g in after]
    assert focus in targets


def test_seek_lands_on_target_frame_then_clock_is_linear() -> None:
    recs = records("seek_record_goal.jsonl")
    seek = first_out(recs, "SeekReplay")
    target = seek["msg"]["Data"]["Frame"]
    after = [(ns, g) for ns, g in updates(recs) if ns > seek["mono_ns"]]
    landed = next(i for i, (_, g) in enumerate(after) if target <= g["Frame"] <= target + 90)
    t0 = after[landed][0]
    steady = [(ns, g["Elapsed"]) for ns, g in after[landed:] if ns - t0 > SEEK_SETTLE_S * 1e9]
    (ns_a, el_a), (ns_b, el_b) = steady[0], steady[-1]
    slope = (el_b - el_a) / ((ns_b - ns_a) / 1e9)
    assert slope == pytest.approx(1.0, abs=0.01)


def test_goal_scored_names_scorer_by_shortcut() -> None:
    recs = records("seek_record_goal.jsonl")
    incoming = [r["msg"] for r in recs if r["dir"] == "in"]
    goals = [data(m) for m in incoming if m.get("Event") == "GoalScored"]
    assert len(goals) == 1
    assert isinstance(goals[0]["Scorer"]["Shortcut"], int)


async def test_fake_replays_real_trace() -> None:
    async with (
        FakeStatsApi.from_trace(TRACES / "seek_record_goal.jsonl") as fake,
        connect(fake.url, ping_interval=None, max_size=None) as ws,
    ):
        first = json.loads(await ws.recv())
    assert first["Event"]
    assert isinstance(first["Data"], str)
