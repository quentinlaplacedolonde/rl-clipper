"""Le faux serveur Stats API se comporte comme décrit (rejeu de trace, commandes, réactions)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from tests.fakes.fake_statsapi import FakeStatsApi, load_trace


def update_state(frame: int) -> dict[str, Any]:
    return {"Event": "UpdateState", "Data": {"Game": {"bReplay": True, "Frame": frame}}}


def write_trace(path: Path) -> None:
    lines = [
        {"ts": "t0", "mono_ns": 1_000_000, "dir": "in", "msg": update_state(10)},
        {"ts": "t1", "mono_ns": 2_000_000, "dir": "out", "msg": {"Command": "SeekReplay"}},
        {"ts": "t2", "mono_ns": 3_000_000, "dir": "in", "msg": update_state(11)},
        {"ts": "t3", "mono_ns": 4_000_000, "dir": "in", "msg": {"Event": "BallHit", "Data": {}}},
    ]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", "utf-8")


def test_load_trace_keeps_incoming_only(tmp_path: Path) -> None:
    trace = tmp_path / "t.jsonl"
    write_trace(trace)
    msgs = load_trace(trace)
    assert [m["Event"] for _, m in msgs] == ["UpdateState", "UpdateState", "BallHit"]
    assert [ns for ns, _ in msgs] == [1_000_000, 3_000_000, 4_000_000]


async def test_replays_trace_in_order(tmp_path: Path) -> None:
    trace = tmp_path / "t.jsonl"
    write_trace(trace)
    async with FakeStatsApi.from_trace(trace, time_scale=1.0) as fake, connect(fake.url) as ws:
        got = [json.loads(await ws.recv()) for _ in range(3)]
    assert [g["Event"] for g in got] == ["UpdateState", "UpdateState", "BallHit"]
    assert got[1]["Data"]["Game"]["Frame"] == 11


async def test_records_commands_and_reacts() -> None:
    def react(cmd: dict[str, Any]) -> Iterable[dict[str, Any]]:
        if cmd.get("Command") == "SeekReplay":
            yield update_state(cmd["Data"]["Frame"])

    async with FakeStatsApi(on_command=react) as fake, connect(fake.url) as ws:
        await ws.send(json.dumps({"Command": "SeekReplay", "Data": {"Frame": 4210}}))
        reply = json.loads(await ws.recv())
    assert fake.received == [{"Command": "SeekReplay", "Data": {"Frame": 4210}}]
    assert reply["Data"]["Game"]["Frame"] == 4210


async def test_push_and_drop_clients() -> None:
    async with FakeStatsApi() as fake, connect(fake.url) as ws:
        await fake.wait_connected()
        await fake.push(update_state(1))
        assert json.loads(await ws.recv())["Data"]["Game"]["Frame"] == 1
        await fake.drop_clients()
        with pytest.raises(ConnectionClosed):
            await ws.recv()
