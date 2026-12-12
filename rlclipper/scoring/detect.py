"""Détection des actions (but, passe, tir cadré, arrêt, tir arrêté, démo, aérien).

Specs : tableau « Détection des actions » et ses précisions (constantes de terrain, hauteurs,
variables des règles). Fonction pure : MatchData + trajectoires -> actions du joueur suivi,
avec le contexte (`ctx`) que lisent les règles de scoring.yaml.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from rlclipper.analysis.models import GoalEvent, MatchData, Touch
from rlclipper.analysis.tracks import Array, BallTrack, PlayerTracks
from rlclipper.scoring.models import Action, MomentKind

# Terrain (uu, uu/s²) — décision du 12/12/2026, à vérifier sur les replays de référence.
GOAL_Y = 5120.0
GOAL_HALF_WIDTH = 893.0
GOAL_HEIGHT = 643.0
GRAVITY = 650.0
FIELD_HALF_X = 4096.0
WALL_MARGIN = 150.0  # voiture à moins de 150 uu d'un mur = sur le mur, pas en l'air
GROUND_Z = 50.0  # voiture sous 50 uu = au sol
AERIAL_Z = 300.0  # voiture au-dessus de 300 uu = en l'air (specs)
UU_PER_S_TO_KMH = 0.036

HORIZON_S = 2.0  # extrapolation balistique (tir cadré, arrêt)
NO_GOAL_AFTER_SAVE_S = 3.0
AERIAL_THEN_GOAL_S = 3.0
DEMO_SHOT_WINDOW_S = 1.0


def attacked_goal_y(team: int) -> float:
    """But visé : l'équipe 0 (bleue) défend y < 0, donc attaque y > 0."""
    return GOAL_Y if team == 0 else -GOAL_Y


def time_to_goal(
    pos: Array, vel: Array, goal_y: float, horizon_s: float = HORIZON_S
) -> float | None:
    """Instant où la trajectoire balistique (sans rebond) franchit le cadre en `goal_y`, ou None.

    Une trajectoire qui passe sous le sol au moment du franchissement est comptée comme roulante.
    """
    vy = float(vel[1])
    if vy == 0 or math.copysign(1, vy) != math.copysign(1, goal_y - float(pos[1])):
        return None
    t = (goal_y - float(pos[1])) / vy
    if t < 0 or t > horizon_s:
        return None
    x = float(pos[0]) + float(vel[0]) * t
    z = max(0.0, float(pos[2]) + float(vel[2]) * t - 0.5 * GRAVITY * t * t)
    if abs(x) <= GOAL_HALF_WIDTH and z <= GOAL_HEIGHT:
        return t
    return None


@dataclass(frozen=True)
class _Ctx:
    match: MatchData
    ball: BallTrack
    cars: PlayerTracks
    tracked: str
    teams: dict[str, int]

    @property
    def team(self) -> int:
        return self.teams[self.tracked]

    def score_before(self, t: float) -> tuple[int, int]:
        before = [g for g in self.match.goals if g.t < t]
        return before[-1].score_after if before else (0, 0)

    def score_diff(self, t: float) -> float:
        s = self.score_before(t)
        return float(s[self.team] - s[1 - self.team])

    def goal_within(self, start: float, end: float) -> GoalEvent | None:
        return next((g for g in self.match.goals if start < g.t <= end), None)

    def is_shot(self, touch: Touch) -> float | None:
        """Temps avant le but adverse si cette touche est un tir cadré, sinon None."""
        team = self.teams.get(touch.player_id)
        if team is None:
            return None
        pos = self.ball.position(touch.t)
        return time_to_goal(pos, self.ball.velocity_after(touch.t), attacked_goal_y(team))

    def airborne(self, player_id: str, t: float) -> bool:
        x, y, z = (float(v) for v in self.cars.position(player_id, t))
        if math.isnan(z) or z <= AERIAL_Z:
            return False
        near_side = abs(x) > FIELD_HALF_X - WALL_MARGIN
        near_back = abs(y) > GOAL_Y - WALL_MARGIN
        return not (near_side or near_back)


def detect(match: MatchData, ball: BallTrack, cars: PlayerTracks, tracked_id: str) -> list[Action]:
    """Toutes les actions du joueur suivi, triées par instant."""
    teams: dict[str, int] = {p.id: p.team for p in match.players}
    if tracked_id not in teams:
        raise ValueError(f"joueur suivi absent du replay : {tracked_id}")
    c = _Ctx(match, ball, cars, tracked_id, teams)
    actions = [
        *_goals(c),
        *_assists(c),
        *_saves(c),
        *_shots_saved(c),
        *_demos(c),
        *_aerials(c),
    ]
    return sorted(actions, key=lambda a: (a.t_event, a.kind.value))


def _last_touch(c: _Ctx, player_id: str, before: float) -> Touch | None:
    return next(
        (x for x in reversed(c.match.touches) if x.player_id == player_id and x.t <= before), None
    )


def _final_score(c: _Ctx) -> tuple[int, int]:
    return c.match.goals[-1].score_after if c.match.goals else (0, 0)


def _goals(c: _Ctx) -> list[Action]:
    final = _final_score(c)
    winner_team = 0 if final[0] > final[1] else 1 if final[1] > final[0] else None
    out = []
    for g in c.match.goals:
        if g.scorer_id != c.tracked:
            continue
        shot = _last_touch(c, g.scorer_id, g.t)
        ball_z = shot.ball_pos.z if shot else float(c.ball.position(g.t)[2])
        # But de la victoire : l'équipe gagnante passe à (score final du perdant + 1) ;
        # ses buts ne font que monter, elle ne sera donc plus jamais rejointe.
        winner = winner_team == g.team and g.score_after[g.team] == final[1 - g.team] + 1
        out.append(
            Action(
                kind=MomentKind.GOAL,
                t_event=g.t,
                player_id=c.tracked,
                ctx={
                    "ball_z": ball_z,
                    "shot_kmh": g.speed_kmh,
                    "clock_s": g.clock_s,
                    "overtime": g.overtime,
                    "equalizer": g.score_after[0] == g.score_after[1],
                    "winner": winner,
                },
            )
        )
    return out


def _assists(c: _Ctx) -> list[Action]:
    out = []
    for g in c.match.goals:
        if g.assister_id != c.tracked:
            continue
        passe = _last_touch(c, c.tracked, g.t)
        t = passe.t if passe else g.t
        ball_z = passe.ball_pos.z if passe else float(c.ball.position(g.t)[2])
        out.append(
            Action(
                kind=MomentKind.ASSIST,
                t_event=t,
                player_id=c.tracked,
                ctx={"ball_z": ball_z},
                goal_t=g.t,
            )
        )
    return out


def _saves(c: _Ctx) -> list[Action]:
    own_goal = -attacked_goal_y(c.team)
    out = []
    for touch in c.match.touches:
        if touch.player_id != c.tracked:
            continue
        pos = c.ball.position(touch.t)
        ttg = time_to_goal(pos, c.ball.velocity_before(touch.t), own_goal)
        if ttg is None or c.goal_within(touch.t, touch.t + NO_GOAL_AFTER_SAVE_S):
            continue
        out.append(
            Action(
                kind=MomentKind.SAVE,
                t_event=touch.t,
                player_id=c.tracked,
                ctx={
                    "time_to_goal_s": ttg,
                    "ball_z": touch.ball_pos.z,
                    "score_diff": c.score_diff(touch.t),
                },
            )
        )
    return out


def _shots_saved(c: _Ctx) -> list[Action]:
    """Tir cadré du joueur suivi, puis touche adverse avant le but, et pas de but dans les 3 s."""
    touches = c.match.touches
    out = []
    for i, touch in enumerate(touches):
        if touch.player_id != c.tracked:
            continue
        ttg = c.is_shot(touch)
        if ttg is None:
            continue
        nxt = touches[i + 1] if i + 1 < len(touches) else None
        if nxt is None or c.teams.get(nxt.player_id) == c.team or nxt.t > touch.t + ttg:
            continue
        if c.goal_within(touch.t, nxt.t + NO_GOAL_AFTER_SAVE_S):
            continue
        speed = float(np.linalg.norm(c.ball.velocity_after(touch.t))) * UU_PER_S_TO_KMH
        out.append(
            Action(
                kind=MomentKind.SHOT_SAVED,
                t_event=touch.t,
                player_id=c.tracked,
                ctx={"shot_kmh": speed},
            )
        )
    return out


def _demos(c: _Ctx) -> list[Action]:
    out = []
    for d in c.match.demos:
        if d.attacker_id != c.tracked:
            continue
        victim_shot = any(
            x.player_id == d.victim_id
            and d.t - DEMO_SHOT_WINDOW_S <= x.t <= d.t
            and c.is_shot(x) is not None
            for x in c.match.touches
        )
        attacker_z = float(c.cars.position(c.tracked, d.t)[2])
        out.append(
            Action(
                kind=MomentKind.DEMO,
                t_event=d.t,
                player_id=c.tracked,
                ctx={
                    "victim_had_shot_within_1s": victim_shot,
                    "attacker_z": 0.0 if math.isnan(attacker_z) else attacker_z,
                },
            )
        )
    return out


def _aerials(c: _Ctx) -> list[Action]:
    """Séries de touches en l'air du joueur suivi, sans retour au sol entre elles."""
    chains: list[list[Touch]] = []
    for touch in c.match.touches:
        if touch.player_id != c.tracked or not c.airborne(c.tracked, touch.t):
            continue
        if chains:
            prev = chains[-1][-1]
            z = c.cars.z_between(c.tracked, prev.t, touch.t)
            if len(z) and not np.any(z[~np.isnan(z)] < GROUND_Z) and not np.all(np.isnan(z)):
                chains[-1].append(touch)
                continue
        chains.append([touch])

    out = []
    for chain in chains:
        first, last = chain[0], chain[-1]
        goal = c.goal_within(last.t, last.t + AERIAL_THEN_GOAL_S)
        if goal is not None and goal.scorer_id == c.tracked:
            continue  # le but couvre déjà ce moment
        i0, i1 = c.ball.index(first.t), c.ball.index(last.t)
        max_ball_z = float(np.max(c.ball.pos[i0 : i1 + 1, 2]))
        out.append(
            Action(
                kind=MomentKind.AERIAL,
                t_event=first.t,
                player_id=c.tracked,
                ctx={"extra_aerial_touch": len(chain) - 1, "max_ball_z": max_ball_z},
                chain_start=first.t,
                chain_end=last.t,
            )
        )
    return out
