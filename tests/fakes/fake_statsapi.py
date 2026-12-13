"""Faux serveur Stats API (websockets) qui rejoue les traces .jsonl enregistrées pendant le spike.

Specs : « Tests », niveau Contrat. Le faux ne suppose aucun comportement du jeu :
- il rejoue les messages entrants (`"dir": "in"`) d'une trace, dans l'ordre et au rythme
  enregistré (accéléré par `time_scale`) ;
- il garde chaque commande reçue dans `received` ;
- un test peut décrire la réaction du « jeu » à une commande avec `on_command`, ou pousser
  un message à la main avec `push`.

Format d'une ligne de trace (écrite par spike/spike_statsapi.py) :
    {"ts": "...", "mono_ns": 123, "dir": "in" | "out", "msg": {...}}
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Iterable
from pathlib import Path
from types import TracebackType
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed

Message = dict[str, Any]
CommandHandler = Callable[[Message], Iterable[Message]]


def load_trace(path: Path) -> list[tuple[int, Message]]:
    """Messages entrants d'une trace du spike : (mono_ns, message)."""
    out: list[tuple[int, Message]] = []
    for line in path.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("dir") == "in" and isinstance(rec.get("msg"), dict):
            out.append((int(rec["mono_ns"]), rec["msg"]))
    return out


class FakeStatsApi:
    """À utiliser en `async with FakeStatsApi(...) as fake:` puis se connecter à `fake.url`."""

    def __init__(
        self,
        script: list[tuple[int, Message]] | None = None,
        *,
        time_scale: float = 0.0,
        on_command: CommandHandler | None = None,
    ) -> None:
        self.script = script or []
        self.time_scale = time_scale  # 0 = sans attente, 1 = temps réel, 0.1 = 10x plus vite
        self.on_command = on_command
        self.received: list[Message] = []
        self._server: Server | None = None
        self._clients: set[ServerConnection] = set()
        self._connected = asyncio.Event()

    @classmethod
    def from_trace(cls, path: Path, **kwargs: Any) -> FakeStatsApi:
        return cls(load_trace(path), **kwargs)

    @property
    def url(self) -> str:
        assert self._server is not None, "serveur non démarré"
        port = next(iter(self._server.sockets)).getsockname()[1]
        return f"ws://127.0.0.1:{port}"

    async def __aenter__(self) -> FakeStatsApi:
        self._server = await serve(self._handle, "127.0.0.1", 0)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.close()

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def wait_connected(self, timeout_s: float = 2.0) -> None:
        await asyncio.wait_for(self._connected.wait(), timeout_s)

    async def push(self, msg: Message) -> None:
        """Envoie un message à tous les clients connectés."""
        raw = json.dumps(msg)
        for ws in list(self._clients):
            try:
                await ws.send(raw)
            except ConnectionClosed:
                self._clients.discard(ws)

    async def drop_clients(self) -> None:
        """Coupe les connexions (pour tester la reconnexion, E_STATSAPI_LOST)."""
        for ws in list(self._clients):
            await ws.close()
        self._clients.clear()

    async def _handle(self, ws: ServerConnection) -> None:
        self._clients.add(ws)
        self._connected.set()
        player = asyncio.create_task(self._play_script(ws))
        try:
            async for raw in ws:
                msg = json.loads(raw)
                self.received.append(msg)
                if self.on_command is not None:
                    for reply in self.on_command(msg):
                        await ws.send(json.dumps(reply))
        except ConnectionClosed:
            pass
        finally:
            player.cancel()
            self._clients.discard(ws)

    async def _play_script(self, ws: ServerConnection) -> None:
        prev_ns: int | None = None
        try:
            for mono_ns, msg in self.script:
                if prev_ns is not None and self.time_scale > 0:
                    await asyncio.sleep((mono_ns - prev_ns) / 1e9 * self.time_scale)
                else:
                    await asyncio.sleep(0)  # rend la main : fermeture rapide des connexions
                prev_ns = mono_ns
                await ws.send(json.dumps(msg))
        except ConnectionClosed:
            pass
