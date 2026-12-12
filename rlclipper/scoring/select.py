"""Fusion des fenêtres, sélection 3 à 6 moments sous 55 s, ordre accroche/corps/final.

Specs : « Sélection » (pseudo-code fourni).
"""

from __future__ import annotations

from rlclipper.config.settings import Selection
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.scoring.models import Moment, MomentKind

MIN_TOTAL_S = 30.0  # durée minimale du clip
WIDEN_STEP_S = 0.5  # élargissement de chaque côté, par pas
WIDEN_MAX_S = 2.0  # élargissement maximal par moment (somme des deux côtés)


def merge_overlaps(moments: list[Moment]) -> list[Moment]:
    """Union des fenêtres qui se chevauchent (ou se touchent) : score max, raisons cumulées.

    Le moment fusionné garde l'id, le type, l'instant clé et l'étiquette du mieux noté.
    """
    merged: list[Moment] = []
    for m in sorted(moments, key=lambda m: (m.t_start, m.id)):
        if merged and m.t_start <= merged[-1].t_end:
            prev = merged[-1]
            best = prev if (prev.score, -prev.t_event) >= (m.score, -m.t_event) else m
            reasons = prev.reasons + [r for r in m.reasons if r not in prev.reasons]
            merged[-1] = best.model_copy(
                update={
                    "t_start": prev.t_start,
                    "t_end": max(prev.t_end, m.t_end),
                    "reasons": reasons,
                }
            )
        else:
            merged.append(m)
    return merged


def _widen(picked: list[Moment], duration_s: float | None) -> list[Moment]:
    """Élargit de 0,5 s de chaque côté jusqu'à 30 s au total ou +2 s par moment."""
    total = sum(m.duration for m in picked)
    grown = 0.0
    while total < MIN_TOTAL_S and grown + 2 * WIDEN_STEP_S <= WIDEN_MAX_S:
        grown += 2 * WIDEN_STEP_S
        widened = []
        for m in picked:
            t_start = max(0.0, m.t_start - WIDEN_STEP_S)
            t_end = m.t_end + WIDEN_STEP_S
            if duration_s is not None:
                t_end = min(t_end, duration_s)
            widened.append(m.model_copy(update={"t_start": t_start, "t_end": t_end}))
        picked = widened
        total = sum(m.duration for m in picked)
    return picked


def select(moments: list[Moment], sel: Selection, duration_s: float | None = None) -> list[Moment]:
    """Moments retenus, dans l'ordre du clip : [accroche, *corps (ordre du match), dernier but].

    Moins de `min_moments` dans le replay : tout est gardé (l'interface le signale).
    Aucun moment noté au-dessus de 0 : E_NO_MOMENTS.
    """
    candidates = [m for m in moments if m.score > 0]
    if not candidates:
        raise ClipperError(
            ErrorCode.NO_MOMENTS,
            "Aucun moment intéressant trouvé dans ce replay.",
            "Élargis la recherche aux touches aériennes, ou choisis un autre replay.",
        )
    merged = merge_overlaps(candidates)
    picked: list[Moment] = []
    total = 0.0
    for m in sorted(merged, key=lambda m: (-m.score, m.t_start)):
        if len(picked) >= sel.max_moments:
            break
        if total + m.duration > sel.max_total_s and len(picked) >= sel.min_moments:
            continue
        picked.append(m)
        total += m.duration
    picked = _widen(picked, duration_s)
    picked = [m.model_copy(update={"selected": True}) for m in picked]

    hook = picked[0]  # trié par score décroissant puis chronologique : le meilleur, le plus tôt
    body = sorted(picked[1:], key=lambda m: m.t_start)
    last_goal = next((m for m in reversed(body) if m.kind == MomentKind.GOAL), None)
    if last_goal is not None:
        body.remove(last_goal)
        body.append(last_goal)
    return [hook, *body]


def mark_selected(moments: list[Moment], selected: list[Moment]) -> list[Moment]:
    """Tous les moments fusionnés, chronologiques, avec `selected` à jour (pour moments.json)."""
    chosen = {m.id: m for m in selected}
    return sorted(
        (chosen.get(m.id, m.model_copy(update={"selected": False})) for m in moments),
        key=lambda m: m.t_start,
    )
