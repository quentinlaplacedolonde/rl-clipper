"""SubtrActorParser sur les replays de référence (hors de Git : sauté en CI)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from rlclipper.analysis.models import MatchData
from rlclipper.analysis.parsers.subtr_actor import SubtrActorParser
from rlclipper.analysis.tracks import BallTrack, PlayerTracks
from rlclipper.storage.workspace import Workspace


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
