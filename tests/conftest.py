"""Fixtures partagées."""

from __future__ import annotations

from pathlib import Path

import pytest

REPLAYS_DIR = Path(__file__).parent / "fixtures" / "replays"


@pytest.fixture(scope="session")
def reference_replays() -> list[Path]:
    """Replays de référence de Quentin. Hors de Git : le test est sauté s'il n'y en a aucun (CI)."""
    replays = sorted(REPLAYS_DIR.glob("*.replay"))
    if not replays:
        pytest.skip("aucun replay dans tests/fixtures/replays/ (hors de Git, PC de Quentin)")
    return replays
