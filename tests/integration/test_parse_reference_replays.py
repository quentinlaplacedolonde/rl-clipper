"""SubtrActorParser sur les replays de référence (hors de Git : sauté en CI)."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from rlclipper.analysis.models import MatchData
from rlclipper.analysis.parsers.rrrocket import RrrocketParser
from rlclipper.analysis.parsers.subtr_actor import SubtrActorParser
from rlclipper.analysis.tracks import BallTrack, PlayerTracks
from rlclipper.storage.workspace import Workspace, default_root


@pytest.fixture(scope="module")
def parsed(
    reference_replays: list[Path], tmp_path_factory: pytest.TempPathFactory
) -> list[tuple[Path, MatchData]]:
    ws = Workspace(tmp_path_factory.mktemp("ws")).ensure()
    parser = SubtrActorParser(ws.cache)
    return [(p, parser.parse(p)) for p in reference_replays]


def test_every_reference_replay_parses(parsed: list[tuple[Path, MatchData]]) -> None:
    import subtr_actor

    for path, m in parsed:
        headers = dict(subtr_actor.get_replay_meta(str(path))["replay_meta"]["all_headers"])
        assert m.frame_count == headers["NumFrames"], path.name
        goals = m.goals
        assert len(goals) == headers.get("Team0Score", 0) + headers.get("Team1Score", 0)
        if goals:
            assert goals[-1].score_after == (
                headers.get("Team0Score", 0),
                headers.get("Team1Score", 0),
            )
        frames = [g.frame for g in goals]
        assert frames == sorted(frames)
        ids = {p.id for p in m.players}
        assert all(g.scorer_id in ids for g in goals)
        assert all(t.player_id in ids for t in m.touches)


def test_tracks_match_frames(parsed: list[tuple[Path, MatchData]]) -> None:
    for _, m in parsed:
        ball = BallTrack.load(Path(m.ball_track))
        cars = PlayerTracks.load(Path(m.players_track))
        assert len(ball.t) == m.frame_count == len(cars.t)
        assert np.all(np.diff(ball.t) > 0)
        assert np.isfinite(ball.pos).all()


def rrrocket_binary() -> Path | None:
    """Binaire rrrocket : $RLCLIPPER_RRROCKET, sinon le dossier tools de l'espace de travail."""
    env = os.environ.get("RLCLIPPER_RRROCKET")
    if env:
        return Path(env)
    found = sorted((default_root() / "tools" / "rrrocket").glob("**/rrrocket*.exe"))
    return found[-1] if found else None


def test_rrrocket_agrees_with_subtr_actor(
    parsed: list[tuple[Path, MatchData]], tmp_path: Path
) -> None:
    binary = rrrocket_binary()
    if binary is None or not binary.is_file():
        pytest.skip("rrrocket absent (binaire optionnel)")
    parser = RrrocketParser(binary, Workspace(tmp_path).ensure().cache)
    for path, a in parsed:
        r = parser.parse(path)
        assert r.frame_count == a.frame_count, path.name
        assert len(r.goals) == len(a.goals)
        for ga, gr in zip(a.goals, r.goals, strict=True):
            assert (
                abs(ga.frame - gr.frame) <= 1
            )  # en-tête et événement peuvent différer d'une frame
            assert (ga.scorer_id, ga.score_after) == (gr.scorer_id, gr.score_after)
        assert [(d.frame, d.attacker_id, d.victim_id) for d in r.demos] == [
            (d.frame, d.attacker_id, d.victim_id) for d in a.demos
        ]
        assert abs(len(r.touches) - len(a.touches)) <= 2  # 1 écart sur ~1 600 touches
