"""Détection des actions sur des trajectoires synthétiques (30 Hz, 60 s)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from rlclipper.analysis.models import (
    DemoEvent,
    GoalEvent,
    MatchData,
    PlayerInfo,
    Touch,
    Vec3,
)
from rlclipper.analysis.tracks import BallTrack, PlayerTracks
from rlclipper.scoring.detect import GOAL_Y, detect, time_to_goal
from rlclipper.scoring.models import Action, MomentKind

FPS = 30
T = np.arange(0, 60, 1 / FPS)
IDS = ("p1", "p2", "o1")  # p1 = joueur suivi (équipe 0, défend y < 0), o1 = adversaire
TEAMS = {"p1": 0, "p2": 0, "o1": 1}


class World:
    def __init__(self) -> None:
        self.ball = np.tile([0.0, 0.0, 93.0], (len(T), 1))
        self.cars = np.zeros((len(T), len(IDS), 3))
        self.cars[:, :, 2] = 17.0
        self.cars[:, 0, 0] = -1000  # p1
        self.cars[:, 1, 0] = 1000  # p2
        self.cars[:, 2, 1] = 3000  # o1
        self.goals: list[GoalEvent] = []
        self.touches: list[Touch] = []
        self.demos: list[DemoEvent] = []

    def ball_move(
        self, t0: float, t1: float, p0: tuple[float, float, float], v: tuple[float, float, float]
    ) -> None:
        m = (t0 <= T) & (t1 > T)
        self.ball[m] = np.array(p0) + np.outer(T[m] - t0, v)

    def car(self, pid: str, t0: float, t1: float, z: float, x: float | None = None) -> None:
        m = (t0 <= T) & (t1 > T)
        self.cars[m, IDS.index(pid), 2] = z
        if x is not None:
            self.cars[m, IDS.index(pid), 0] = x

    def touch(self, pid: str, t: float) -> None:
        i = int(np.argmin(np.abs(T - t)))
        x, y, z = self.ball[i]
        self.touches.append(
            Touch(
                t=t,
                frame=i,
                player_id=pid,
                ball_pos=Vec3(x=x, y=y, z=z),
                ball_speed_kmh=0,
                aerial=False,
            )
        )

    def goal(
        self,
        t: float,
        scorer: str,
        score: tuple[int, int],
        assister: str | None = None,
        **kw: object,
    ) -> None:
        self.goals.append(
            GoalEvent(
                t=t,
                frame=int(t * FPS),
                scorer_id=scorer,
                assister_id=assister,
                team=TEAMS[scorer],  # type: ignore[arg-type]
                speed_kmh=float(kw.get("speed", 90.0)),  # type: ignore[arg-type]
                score_after=score,
                clock_s=float(kw.get("clock", 100.0)),  # type: ignore[arg-type]
                overtime=bool(kw.get("overtime", False)),
            )
        )

    def run(self, tracked: str = "p1") -> list[Action]:
        match = MatchData(
            replay_sha256="0" * 64,
            arena="Stadium_P",
            duration_s=60,
            fps=FPS,
            frame_count=len(T),
            players=[
                PlayerInfo(id=p, name=p, team=TEAMS[p], is_tracked=p == tracked)  # type: ignore[arg-type]
                for p in IDS
            ],
            goals=sorted(self.goals, key=lambda g: g.t),
            touches=sorted(self.touches, key=lambda x: x.t),
            demos=self.demos,
            ball_track="ball.npz",
            players_track="players.npz",
            parser="test",
        )
        return detect(match, BallTrack(T, self.ball), PlayerTracks(T, IDS, self.cars), tracked)


def kinds(actions: list[Action]) -> list[MomentKind]:
    return [a.kind for a in actions]


# --- balistique ---


def test_time_to_goal_straight_shot() -> None:
    t = time_to_goal(np.array([0.0, 2000, 93]), np.array([0.0, 3000, 0]), GOAL_Y)
    assert t == pytest.approx(3120 / 3000)


@pytest.mark.parametrize(
    ("pos", "vel"),
    [
        ((0, 2000, 93), (0, -3000, 0)),  # s'éloigne
        ((0, 0, 93), (0, 1000, 0)),  # trop lent (5,1 s)
        ((1500, 4000, 93), (0, 2000, 0)),  # à côté du poteau
        ((0, 4000, 900), (0, 3000, 0)),  # au-dessus de la barre
        ((0, 2000, 93), (0, 0, 0)),  # immobile
    ],
)
def test_time_to_goal_misses(pos: tuple[float, ...], vel: tuple[float, ...]) -> None:
    assert time_to_goal(np.array(pos), np.array(vel), GOAL_Y) is None


def test_time_to_goal_gravity_brings_lob_under_bar() -> None:
    # 1000 uu de haut, descend sous la barre (643) avant d'arriver : cadré
    assert time_to_goal(np.array([0.0, 3500, 1000]), np.array([0.0, 1500, 0]), GOAL_Y)


# --- actions ---


def test_goal_context() -> None:
    w = World()
    w.ball_move(9, 11, (0, 3000, 400), (0, 2000, 0))
    w.touch("p1", 10)
    w.goal(11, "p1", (1, 1), clock=8, speed=112)
    w.goal(20, "o1", (1, 2))
    w.goal(30, "p1", (2, 2), assister="p2")
    w.goal(50, "p1", (3, 2), overtime=True)
    goals = [a for a in w.run() if a.kind == MomentKind.GOAL]
    assert [a.t_event for a in goals] == [11, 30, 50]
    first = goals[0].ctx
    assert first["ball_z"] == pytest.approx(400)
    assert (first["shot_kmh"], first["clock_s"]) == (112, 8)
    assert first["equalizer"] is True and first["winner"] is False
    assert goals[2].ctx["winner"] is True and goals[2].ctx["overtime"] is True


def test_winner_goal_is_the_decisive_one() -> None:
    w = World()
    w.goal(10, "p1", (1, 0))
    w.goal(20, "p1", (2, 0))  # final 3-1 : le 2-0 donne l'avance définitive (1 + 1)
    w.goal(30, "o1", (2, 1))
    w.goal(40, "p1", (3, 1))
    goals = [a for a in w.run() if a.kind == MomentKind.GOAL]
    assert [a.ctx["winner"] for a in goals] == [False, True, False]


def test_assist_anchored_on_goal() -> None:
    w = World()
    w.ball_move(14, 16, (0, 1000, 500), (0, 500, 0))
    w.touch("p1", 14.5)
    w.touch("p2", 15.2)
    w.goal(16, "p2", (1, 0), assister="p1")
    (assist,) = [a for a in w.run() if a.kind == MomentKind.ASSIST]
    assert assist.t_event == 14.5 and assist.goal_t == 16
    assert assist.ctx["ball_z"] == pytest.approx(500)


def save_world(goal_after: bool = False) -> World:
    w = World()
    w.ball_move(19, 20, (0, -1500, 93), (0, -2000, 0))  # fonce vers le but bleu (y < 0)
    w.ball_move(20, 22, (0, -3500, 93), (0, 2000, 0))  # renvoyée
    w.goal(5, "o1", (0, 1))
    w.touch("p1", 20)
    if goal_after:
        w.goal(22, "o1", (0, 2))
    return w


def test_save() -> None:
    (save,) = [a for a in save_world().run() if a.kind == MomentKind.SAVE]
    assert save.t_event == 20
    assert save.ctx["time_to_goal_s"] == pytest.approx((5120 - 3500) / 2000, abs=0.05)
    assert save.ctx["score_diff"] == -1


def test_no_save_if_goal_follows() -> None:
    assert MomentKind.SAVE not in kinds(save_world(goal_after=True).run())


def test_save_by_teammate_is_not_ours() -> None:
    w = save_world()
    w.touches[0] = w.touches[0].model_copy(update={"player_id": "p2"})
    assert MomentKind.SAVE not in kinds(w.run())


def test_shot_saved() -> None:
    w = World()
    w.ball_move(30, 30.8, (0, 2000, 93), (0, 3000, 0))
    w.ball_move(30.8, 33, (0, 4400, 93), (0, -2500, 0))
    w.touch("p1", 30)
    w.touch("o1", 30.8)
    (shot,) = [a for a in w.run() if a.kind == MomentKind.SHOT_SAVED]
    assert shot.t_event == 30
    assert shot.ctx["shot_kmh"] == pytest.approx(3000 * 0.036, rel=0.05)


def test_shot_then_goal_is_not_shot_saved() -> None:
    w = World()
    w.ball_move(30, 31.5, (0, 2000, 93), (0, 3000, 0))
    w.touch("p1", 30)
    w.touch("o1", 30.8)
    w.goal(31.5, "p1", (1, 0))
    assert MomentKind.SHOT_SAVED not in kinds(w.run())


def test_demo_on_shooter() -> None:
    w = World()
    w.ball_move(39, 41, (0, -2000, 93), (0, -3000, 0))  # tir de o1 vers le but bleu
    w.touch("o1", 39.5)
    w.car("p1", 39, 41, 450)
    w.demos.append(DemoEvent(t=40, frame=1200, attacker_id="p1", victim_id="o1", aerial=True))
    w.demos.append(DemoEvent(t=45, frame=1350, attacker_id="o1", victim_id="p1", aerial=False))
    (demo,) = [a for a in w.run() if a.kind == MomentKind.DEMO]
    assert demo.ctx == {"victim_had_shot_within_1s": True, "attacker_z": 450}


def test_aerial_chains() -> None:
    w = World()
    w.ball_move(44, 48, (0, 0, 800), (0, 100, 50))
    w.car("p1", 45, 47, 500, x=0)
    for t in (45.2, 46.0, 46.8):
        w.touch("p1", t)
    w.car("p1", 49.9, 50.2, 600, x=0)  # retour au sol entre 47 et 49,9
    w.touch("p1", 50)
    aerials = [a for a in w.run() if a.kind == MomentKind.AERIAL]
    assert [(a.chain_start, a.chain_end, a.ctx["extra_aerial_touch"]) for a in aerials] == [
        (45.2, 46.8, 2),
        (50, 50, 0),
    ]
    assert aerials[0].ctx["max_ball_z"] == pytest.approx(800 + 50 * 2.8, abs=5)


def test_wall_touch_is_not_aerial() -> None:
    w = World()
    w.car("p1", 10, 11, 800, x=4000)
    w.touch("p1", 10.5)
    assert MomentKind.AERIAL not in kinds(w.run())


def test_aerial_followed_by_own_goal_is_covered_by_goal() -> None:
    w = World()
    w.car("p1", 10, 11, 600)
    w.touch("p1", 10.5)
    w.goal(12, "p1", (1, 0))
    assert kinds(w.run()) == [MomentKind.GOAL]


def test_unknown_tracked_player() -> None:
    with pytest.raises(ValueError, match="absent"):
        World().run(tracked="nobody")


def test_tracks_roundtrip(tmp_path: Path) -> None:
    w = World()
    ball, cars = BallTrack(T, w.ball), PlayerTracks(T, IDS, w.cars)
    ball.save(tmp_path / "ball.npz")
    cars.save(tmp_path / "players.npz")
    b2, c2 = BallTrack.load(tmp_path / "ball.npz"), PlayerTracks.load(tmp_path / "players.npz")
    assert np.array_equal(b2.pos, ball.pos) and np.array_equal(b2.t, ball.t)
    assert c2.ids == IDS and np.array_equal(c2.pos, cars.pos)
    assert not (tmp_path / "ball.npz.tmp").exists()


def test_detect_score_select_pipeline() -> None:
    """Chaque type d'action fournit les variables qu'attend le barème par défaut."""
    from rlclipper.config.settings import load_scoring
    from rlclipper.scoring.score import compile_scoring, score_all
    from rlclipper.scoring.select import select

    w = save_world()
    w.ball_move(30, 30.8, (0, 2000, 93), (0, 3000, 0))
    w.touch("p1", 30)
    w.touch("o1", 30.8)
    w.demos.append(DemoEvent(t=40, frame=1200, attacker_id="p1", victim_id="o1", aerial=False))
    w.car("p1", 45, 47, 500, x=0)
    w.touch("p1", 45.5)
    w.touch("p2", 52)
    w.goal(53, "p2", (1, 1), assister="p1")
    w.ball_move(57, 58, (0, 3000, 93), (0, 3000, 0))
    w.touch("p1", 57.5)
    w.goal(58, "p1", (2, 1))
    rules = load_scoring()
    actions = w.run()
    assert set(kinds(actions)) == set(MomentKind)
    moments = score_all(actions, compile_scoring(rules), duration_s=60)
    picked = select(moments, rules.selection, duration_s=60)
    assert picked[-1].kind == MomentKind.GOAL
