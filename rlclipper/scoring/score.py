"""Notation déterministe : base + bonus, plafonné à max_score ; raisons dans Moment.reasons.

Specs : « Notation » (pseudo-code fourni). Même actions + même barème = mêmes moments.
"""

from __future__ import annotations

from dataclasses import dataclass

from rlclipper.config.settings import Bonus, ConfigError, KindRules, ScoringRules
from rlclipper.scoring.models import Action, Moment, MomentKind
from rlclipper.scoring.rules import Rule, RuleError, compile_rule

KIND_LABELS: dict[MomentKind, str] = {
    MomentKind.GOAL: "But",
    MomentKind.SAVE: "Arrêt",
    MomentKind.ASSIST: "Passe décisive",
    MomentKind.DEMO: "Démo",
    MomentKind.AERIAL: "Aérien",
    MomentKind.SHOT_SAVED: "Tir arrêté",
}

# Mots ajoutés à l'étiquette quand le bonus du même nom s'applique (gabarits du mode Règles).
# Un bonus ajouté par le joueur dans scoring.yaml sans entrée ici n'apparaît pas dans l'étiquette.
BONUS_LABELS: dict[str, str] = {
    "late": "dernière seconde",
    "decisive": "décisif",
    "on_line": "sur la ligne",
    "close_game": "match serré",
    "denied_shot": "tir empêché",
    "high": "très haut",
}
AERIAL_BONUSES = {"aerial", "aerial_pass"}  # « But aérien », « Passe décisive aérienne »
SPEED_BONUS = "fast_shot"  # « 112 km/h », lu dans ctx["shot_kmh"]


@dataclass(frozen=True)
class CompiledBonus:
    name: str
    points: int
    when: Rule | None
    per: str | None

    def count(self, action: Action) -> int:
        """Nombre de fois où le bonus s'applique (0 ou 1 pour `when`, n pour `per`)."""
        if self.when is not None:
            return int(self.when.evaluate(action.ctx))
        assert self.per is not None
        value = action.ctx.get(self.per, 0)
        return max(0, int(value))


@dataclass(frozen=True)
class CompiledRules:
    rules: ScoringRules
    bonuses: dict[MomentKind, tuple[CompiledBonus, ...]]


def compile_scoring(rules: ScoringRules) -> CompiledRules:
    """Compile toutes les règles `when` une fois ; une règle invalide est une ConfigError."""
    out: dict[MomentKind, tuple[CompiledBonus, ...]] = {}
    for kind_name, kind in rules.kinds.items():
        out[MomentKind(kind_name)] = tuple(
            _compile_bonus(kind_name, name, b) for name, b in kind.bonus.items()
        )
    return CompiledRules(rules, out)


def _compile_bonus(kind: str, name: str, b: Bonus) -> CompiledBonus:
    try:
        when = compile_rule(b.when) if b.when is not None else None
    except RuleError as e:
        raise ConfigError(f"scoring.yaml, {kind}.bonus.{name} : {e}") from e
    return CompiledBonus(name, b.points, when, b.per)


def window(action: Action, kind: KindRules, duration_s: float | None = None) -> tuple[float, float]:
    w = kind.window
    if w.anchor == "goal" and action.goal_t is not None:
        start, end = action.goal_t, action.goal_t
    elif w.anchor == "chain":
        start = action.chain_start if action.chain_start is not None else action.t_event
        end = action.chain_end if action.chain_end is not None else action.t_event
    else:
        start, end = action.t_event, action.t_event
    t_start = max(0.0, start - w.before)
    t_end = end + w.after
    if duration_s is not None:
        t_end = min(t_end, duration_s)
    return t_start, t_end


def label(action: Action, applied: list[str]) -> str:
    base = KIND_LABELS[action.kind]
    if AERIAL_BONUSES & set(applied):
        base += " aérienne" if action.kind == MomentKind.ASSIST else " aérien"
    parts = [base]
    if SPEED_BONUS in applied and "shot_kmh" in action.ctx:
        parts.append(f"{float(action.ctx['shot_kmh']):.0f} km/h")
    parts += [BONUS_LABELS[n] for n in applied if n in BONUS_LABELS]
    return " · ".join(parts)


def score(
    action: Action, compiled: CompiledRules, moment_id: str, duration_s: float | None = None
) -> Moment:
    kind = compiled.rules.kinds[action.kind.value]
    pts, reasons, applied = kind.base, [f"base:{kind.base}"], []
    for b in compiled.bonuses[action.kind]:
        n = b.count(action)
        if n:
            pts += b.points * n
            reasons.append(f"{b.name}:+{b.points * n}")
            applied.append(b.name)
    t_start, t_end = window(action, kind, duration_s)
    return Moment(
        id=moment_id,
        kind=action.kind,
        t_event=action.t_event,
        t_start=t_start,
        t_end=t_end,
        score=max(0, min(pts, compiled.rules.max_score)),
        label=label(action, applied),
        reasons=reasons,
        selected=False,
    )


def score_all(
    actions: list[Action], compiled: CompiledRules, duration_s: float | None = None
) -> list[Moment]:
    """Note toutes les actions ; ids m01, m02… dans l'ordre chronologique (stable)."""
    ordered = sorted(actions, key=lambda a: (a.t_event, a.kind.value, a.player_id))
    return [score(a, compiled, f"m{i:02d}", duration_s) for i, a in enumerate(ordered, 1)]
