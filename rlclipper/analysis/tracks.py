"""Trajectoires aux frames du fichier replay : balle (ball.npz) et voitures (players.npz).

Specs : « Extraction (module analysis) ». Positions en uu, temps en secondes de replay.
- ball.npz    : t (N), x (N), y (N), z (N)
- players.npz : t (N), ids (P), x (N, P), y (N, P), z (N, P) ; NaN quand la voiture n'existe
  pas (démolie, pas encore apparue).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np
import numpy.typing as npt

Array = npt.NDArray[np.float64]


def _index(t: Array, at: float) -> int:
    """Indice de l'échantillon le plus proche de `at` (borné au track)."""
    i = int(np.searchsorted(t, at))
    if i <= 0:
        return 0
    if i >= len(t):
        return len(t) - 1
    return i if t[i] - at < at - t[i - 1] else i - 1


@dataclass(frozen=True)
class BallTrack:
    t: Array
    pos: Array  # (N, 3)

    def __post_init__(self) -> None:
        if self.pos.shape != (len(self.t), 3):
            raise ValueError(f"pos doit être de forme (N, 3), reçu {self.pos.shape}")

    @cached_property
    def vel(self) -> Array:
        """Vitesse (uu/s) par différences finies, (N, 3)."""
        if len(self.t) < 2:
            return np.zeros_like(self.pos)
        return np.gradient(self.pos, self.t, axis=0)

    def index(self, at: float) -> int:
        return _index(self.t, at)

    def position(self, at: float) -> Array:
        return np.asarray(self.pos[self.index(at)], dtype=np.float64)

    def velocity_after(self, at: float, frames: int = 2) -> Array:
        """Vitesse quelques frames après `at` (après une touche, la balle est repartie)."""
        i = min(int(np.searchsorted(self.t, at, side="right")) + frames - 1, len(self.t) - 1)
        return np.asarray(self.vel[i], dtype=np.float64)

    def velocity_before(self, at: float, frames: int = 2) -> Array:
        """Vitesse quelques frames avant `at` (trajectoire que la touche a interrompue)."""
        i = max(int(np.searchsorted(self.t, at, side="left")) - frames, 0)
        return np.asarray(self.vel[i], dtype=np.float64)

    def save(self, path: Path) -> None:
        _savez(path, t=self.t, x=self.pos[:, 0], y=self.pos[:, 1], z=self.pos[:, 2])

    @classmethod
    def load(cls, path: Path) -> BallTrack:
        with np.load(path) as d:
            return cls(d["t"].astype(np.float64), np.stack([d["x"], d["y"], d["z"]], axis=1))


@dataclass(frozen=True)
class PlayerTracks:
    t: Array
    ids: tuple[str, ...]
    pos: Array  # (N, P, 3)

    def __post_init__(self) -> None:
        if self.pos.shape != (len(self.t), len(self.ids), 3):
            raise ValueError(f"pos doit être de forme (N, P, 3), reçu {self.pos.shape}")

    def position(self, player_id: str, at: float) -> Array:
        return np.asarray(self.pos[_index(self.t, at), self.ids.index(player_id)], dtype=np.float64)

    def z_between(self, player_id: str, start: float, end: float) -> Array:
        """Hauteurs de la voiture entre deux instants (bornes incluses)."""
        p = self.ids.index(player_id)
        mask = (self.t >= start) & (self.t <= end)
        z: Array = self.pos[mask, p, 2]
        return z

    def save(self, path: Path) -> None:
        _savez(
            path,
            t=self.t,
            ids=np.array(self.ids, dtype=str),
            x=self.pos[:, :, 0],
            y=self.pos[:, :, 1],
            z=self.pos[:, :, 2],
        )

    @classmethod
    def load(cls, path: Path) -> PlayerTracks:
        with np.load(path) as d:
            pos = np.stack([d["x"], d["y"], d["z"]], axis=2).astype(np.float64)
            return cls(d["t"].astype(np.float64), tuple(str(i) for i in d["ids"]), pos)


def _savez(path: Path, **arrays: Array) -> None:
    """np.savez atomique (.tmp puis os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as f:
        np.savez(f, **arrays)  # type: ignore[arg-type]
    os.replace(tmp, path)
