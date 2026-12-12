"""Notation (score.py) et sélection (select.py) sur des actions synthétiques."""

from __future__ import annotations

import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from rlclipper.config.settings import ConfigError, ScoringRules, Selection, load_scoring
from rlclipper.errors import ClipperError, ErrorCode
from rlclipper.scoring.models import Action, Moment, MomentKind
from rlclipper.scoring.score import compile_scoring, score, score_all
from rlclipper.scoring.select import mark_selected, merge_overlaps, select

RULES = compile_scoring(load_scoring())
SEL = Selection(min_moments=3, max_moments=6, max_total_s=55)

GOAL_CTX: dict[str, float | bool] = {
    "ball_z": 100,
    "shot_kmh": 80,
    "clock_s": 120,
    "overtime": False,
    "equalizer": False,
    "winner": False,
}


def goal(t: float, **ctx: float | bool) -> Action:
    return Action(kind=MomentKind.GOAL, t_event=t, player_id="p1", ctx={**GOAL_CTX, **ctx})


def moment(mid: str, t_start: float, t_end: float, s: int, kind: str = "save") -> Moment:
    return Moment(
        id=mid,
        kind=MomentKind(kind),
        t_event=(t_start + t_end) / 2,
        t_start=t_start,
        t_end=t_end,
        score=s,
        label=mid,
        reasons=[f"base:{s}"],
        selected=False,
    )


# --- notation ---


def test_plain_goal() -> None:
    m = score(goal(52.0), RULES, "m01")
    assert m.score == 50
    assert m.reasons == ["base:50"]
    assert (m.t_start, m.t_end) == (48.0, 54.0)
    assert m.label == "But"
    assert m.selected is False


def test_goal_with_all_bonuses_is_capped() -> None:
    a = goal(52.0, ball_z=400, shot_kmh=112.4, clock_s=3, winner=True)
    m = score(a, RULES, "m01")
    assert m.reasons == ["base:50", "aerial:+15", "fast_shot:+10", "late:+10", "decisive:+10"]
    assert m.score == 95
    assert m.label == "But aérien · 112 km/h · dernière seconde · décisif"


def test_cap_at_max_score() -> None:
    rules = load_scoring().model_copy(update={"max_score": 60})
    m = score(goal(10, ball_z=400), compile_scoring(rules), "m01")
    assert m.score == 60


def test_per_bonus_counts() -> None:
    a = Action(
        kind=MomentKind.AERIAL,
        t_event=30.0,
        player_id="p1",
        ctx={"extra_aerial_touch": 2, "max_ball_z": 1300},
        chain_start=30.0,
        chain_end=31.5,
    )
    m = score(a, RULES, "m01")
    assert m.reasons == ["base:20", "chain:+20", "high:+10"]
    assert m.score == 50
    assert (m.t_start, m.t_end) == (28.0, 32.5)  # première touche -2 s, dernière +1 s
    assert m.label == "Aérien · très haut"


def test_assist_window_anchored_on_goal() -> None:
    a = Action(
        kind=MomentKind.ASSIST, t_event=40.0, player_id="p1", ctx={"ball_z": 500}, goal_t=41.2
    )
    m = score(a, RULES, "m01")
    assert (m.t_start, m.t_end) == pytest.approx((37.2, 43.2))
    assert m.label == "Passe décisive aérienne"
    assert m.t_event == 40.0


def test_window_clamped_to_replay() -> None:
    m = score(goal(1.0), RULES, "m01", duration_s=2.5)
    assert (m.t_start, m.t_end) == (0.0, 2.5)


def test_missing_context_variable_fails_loudly() -> None:
    a = Action(kind=MomentKind.GOAL, t_event=1, player_id="p1", ctx={"ball_z": 1})
    with pytest.raises(ValueError, match="shot_kmh"):
        score(a, RULES, "m01")


def test_invalid_when_is_config_error() -> None:
    data = load_scoring().model_dump()
    data["kinds"]["goal"]["bonus"]["aerial"]["when"] = "ball_z >"
    with pytest.raises(ConfigError, match=r"goal\.bonus\.aerial"):
        compile_scoring(ScoringRules.model_validate(data))


def test_score_all_ids_are_chronological() -> None:
    moments = score_all([goal(90), goal(10), goal(50)], RULES)
    assert [(m.id, m.t_event) for m in moments] == [("m01", 10), ("m02", 50), ("m03", 90)]


def test_scoring_is_deterministic() -> None:
    actions = [goal(90, ball_z=400), goal(10, clock_s=5), goal(50)]
    assert score_all(actions, RULES) == score_all(list(reversed(actions)), RULES)


# --- fusion ---


def test_merge_keeps_best_and_union() -> None:
    merged = merge_overlaps([moment("m01", 10, 16, 40), moment("m02", 14, 20, 70, "goal")])
    (m,) = merged
    assert (m.id, m.kind, m.score) == ("m02", MomentKind.GOAL, 70)
    assert (m.t_start, m.t_end) == (10, 20)
    assert m.reasons == ["base:40", "base:70"]


def test_merge_touching_windows_and_keeps_separate() -> None:
    merged = merge_overlaps(
        [moment("m01", 10, 16, 40), moment("m02", 16, 20, 30), moment("m03", 30, 35, 20)]
    )
    assert [(m.id, m.t_start, m.t_end) for m in merged] == [("m01", 10, 20), ("m03", 30, 35)]


@given(
    st.lists(
        st.tuples(st.floats(0, 300), st.floats(0.5, 10), st.integers(1, 100)),
        min_size=1,
        max_size=30,
    )
)
def test_merge_properties(raw: list[tuple[float, float, int]]) -> None:
    ms = [moment(f"m{i:02d}", s, s + d, sc) for i, (s, d, sc) in enumerate(raw)]
    merged = merge_overlaps(ms)
    # aucune fenêtre ne se chevauche, triées
    for a, b in itertools.pairwise(merged):
        assert a.t_end < b.t_start
    # chaque moment d'origine est couvert par une fenêtre fusionnée
    for m in ms:
        assert any(x.t_start <= m.t_start and m.t_end <= x.t_end for x in merged)
    # le meilleur score est conservé
    assert max(m.score for m in merged) == max(m.score for m in ms)


# --- sélection ---


def test_selection_order_hook_body_final() -> None:
    ms = [
        moment("m01", 10, 16, 50, "goal"),
        moment("m02", 40, 46, 95, "goal"),
        moment("m03", 70, 75, 40, "save"),
        moment("m04", 100, 106, 60, "goal"),
        moment("m05", 130, 135, 45, "demo"),
    ]
    picked = select(ms, SEL)
    assert [m.id for m in picked] == ["m02", "m01", "m03", "m05", "m04"]
    assert all(m.selected for m in picked)


def test_selection_respects_max_moments_and_total() -> None:
    ms = [moment(f"m{i:02d}", i * 20, i * 20 + 10, 90 - i) for i in range(10)]
    picked = select(ms, SEL)
    assert len(picked) == 5  # 5 x 10 s = 50 s ; un 6e dépasserait 55 s
    assert sum(m.duration for m in picked) <= 55


def test_selection_keeps_min_moments_even_if_long() -> None:
    ms = [moment(f"m{i:02d}", i * 50, i * 50 + 30, 90 - i) for i in range(4)]
    picked = select(ms, SEL)
    assert len(picked) == 3
    assert {m.id for m in picked} == {"m00", "m01", "m02"}


def test_selection_widens_short_clips() -> None:
    ms = [moment("m01", 10, 16, 50), moment("m02", 40, 46, 60), moment("m03", 70, 76, 40)]
    picked = select(ms, SEL)
    # 18 s au départ : +2 s par moment au plus (2 pas de 0,5 s de chaque côté) -> 24 s
    assert sum(m.duration for m in picked) == pytest.approx(24)
    assert picked[0].t_start == 39.0 and picked[0].t_end == 47.0


def test_selection_widening_stops_at_30s() -> None:
    ms = [moment("m01", 10, 19.5, 50), moment("m02", 40, 49.5, 60), moment("m03", 70, 79.5, 40)]
    picked = select(ms, SEL)  # 28,5 s -> un pas suffit (31,5 s)
    assert sum(m.duration for m in picked) == pytest.approx(31.5)


def test_selection_fewer_than_min_keeps_everything() -> None:
    picked = select([moment("m01", 10, 16, 50)], SEL)
    assert [m.id for m in picked] == ["m01"]


def test_no_moments_raises() -> None:
    with pytest.raises(ClipperError) as e:
        select([], SEL)
    assert e.value.code == ErrorCode.NO_MOMENTS


def test_mark_selected() -> None:
    merged = merge_overlaps(
        [moment("m01", 10, 16, 50), moment("m02", 40, 46, 95), moment("m03", 70, 75, 1)]
    )
    sel = Selection(min_moments=1, max_moments=2, max_total_s=55)
    marked = mark_selected(merged, select(merged, sel))
    assert [(m.id, m.selected) for m in marked] == [("m01", True), ("m02", True), ("m03", False)]
