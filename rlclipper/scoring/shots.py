"""Moments -> ShotList selon le style (Clean : 1 plan ; Hype : plan ralenti en plus pour l'accroche
et le dernier but).

Specs : fin de « Sélection ». En « Clean » un plan par moment, caméra joueur, vitesse 1,0 ;
en « Hype » le moment d'accroche et le dernier but reçoivent un second plan au ralenti (0,5)
sur les 1,5 s autour du contact. Chaque plan commence `pre_roll_s` plus tôt (saut, puis lecture).
"""

from __future__ import annotations

from typing import Literal

from rlclipper.scoring.models import Moment, MomentKind, Shot, ShotList

SLOWMO_SPEED = 0.5
SLOWMO_SPAN_S = 1.5  # durée filmée au ralenti, centrée sur le contact


def _shot(
    moment_id: str,
    rec_start_t: float,
    rec_end_t: float,
    focus_player: str | None,
    pre_roll_s: float,
    speed: float = 1.0,
) -> Shot:
    rec_start_t = max(0.0, rec_start_t)
    return Shot(
        moment_id=moment_id,
        seek_t=max(0.0, rec_start_t - pre_roll_s),
        rec_start_t=rec_start_t,
        rec_end_t=rec_end_t,
        pov="player",
        focus_player=focus_player,
        speed=speed,
    )


def build_shots(
    selection: list[Moment],
    *,
    job_id: str,
    replay_path: str,
    style: Literal["clean", "hype"],
    focus_player: str | None,
    pre_roll_s: float = 1.0,
) -> ShotList:
    """`selection` est dans l'ordre du clip (accroche, corps, final), comme select() la renvoie."""
    slowmo: set[str] = set()
    if style == "hype" and selection:
        slowmo.add(selection[0].id)
        last_goal = next((m for m in reversed(selection) if m.kind == MomentKind.GOAL), None)
        if last_goal is not None:
            slowmo.add(last_goal.id)

    shots: list[Shot] = []
    for m in selection:
        shots.append(_shot(m.id, m.t_start, m.t_end, focus_player, pre_roll_s))
        if m.id in slowmo:
            half = SLOWMO_SPAN_S / 2
            shots.append(
                _shot(
                    m.id,
                    m.t_event - half,
                    m.t_event + half,
                    focus_player,
                    pre_roll_s,
                    speed=SLOWMO_SPEED,
                )
            )
    return ShotList(job_id=job_id, replay_path=replay_path, shots=shots)
