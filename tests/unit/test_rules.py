"""Évaluateur des expressions `when` : cas du barème, erreurs, propriétés (hypothesis)."""

from __future__ import annotations

import contextlib

import pytest
from hypothesis import given
from hypothesis import strategies as st

from rlclipper.config.settings import load_scoring
from rlclipper.scoring.rules import MAX_DEPTH, Context, RuleError, compile_rule


@pytest.mark.parametrize(
    ("src", "ctx", "expected"),
    [
        ("ball_z > 300", {"ball_z": 301}, True),
        ("ball_z > 300", {"ball_z": 300}, False),
        ("shot_kmh > 100", {"shot_kmh": 100.5}, True),
        ("clock_s <= 10 or overtime", {"clock_s": 42, "overtime": True}, True),
        ("clock_s <= 10 or overtime", {"clock_s": 10, "overtime": False}, True),
        ("clock_s <= 10 or overtime", {"clock_s": 11, "overtime": False}, False),
        ("equalizer or winner", {"equalizer": False, "winner": False}, False),
        ("abs(score_diff) <= 1", {"score_diff": -1}, True),
        ("abs(score_diff) <= 1", {"score_diff": -2}, False),
        ("victim_had_shot_within_1s", {"victim_had_shot_within_1s": True}, True),
        ("a > 1 and b < 2 or c", {"a": 2, "b": 3, "c": False}, False),
        ("a > 1 and (b < 2 or c)", {"a": 2, "b": 3, "c": True}, True),
        ("x == -1.5", {"x": -1.5}, True),
        ("x != 0", {"x": 0}, False),
        ("flag == true", {"flag": True}, True),
        ("  ball_z>300  ", {"ball_z": 900}, True),
        ("1 >= 1", {}, True),
    ],
)
def test_evaluate(src: str, ctx: Context, expected: bool) -> None:
    assert compile_rule(src).evaluate(ctx) is expected


def test_or_short_circuits_missing_variables() -> None:
    """Comme Python : `or` s'arrête au premier vrai (une variable absente après n'est pas lue)."""
    assert compile_rule("a or missing").evaluate({"a": True}) is True
    with pytest.raises(RuleError, match="missing"):
        compile_rule("a or missing").evaluate({"a": False})


def test_variables() -> None:
    rule = compile_rule("clock_s <= 10 or (overtime and abs(score_diff) < 2)")
    assert rule.variables == {"clock_s", "overtime", "score_diff"}


@pytest.mark.parametrize(
    "src",
    [
        "",
        "ball_z >",
        "ball_z > 300 300",
        "(a",
        "a)",
        "abs a",
        "and",
        "a and",
        "a < b < c",
        "__import__('os')",
        "a.b",
        "a + 1 > 2",
        "not a",
        "a; b",
        "1e3 > a",
        "x" * 501,
        "(" * (MAX_DEPTH + 1) + "a" + ")" * (MAX_DEPTH + 1),
    ],
)
def test_invalid_syntax(src: str) -> None:
    with pytest.raises(RuleError):
        compile_rule(src)


def test_max_depth_is_allowed() -> None:
    src = "(" * MAX_DEPTH + "a" + ")" * MAX_DEPTH
    assert compile_rule(src).evaluate({"a": True})


@pytest.mark.parametrize(
    ("src", "ctx"),
    [
        ("missing > 1", {}),
        ("abs(flag) > 1", {"flag": True}),
        ("flag > 0", {"flag": True}),
    ],
)
def test_evaluation_errors(src: str, ctx: Context) -> None:
    with pytest.raises(RuleError):
        compile_rule(src).evaluate(ctx)


def test_default_scoring_rules_compile() -> None:
    """Toutes les règles `when` du barème par défaut se compilent."""
    rules = load_scoring()
    names: set[str] = set()
    for kind in rules.kinds.values():
        for bonus in kind.bonus.values():
            if bonus.when is not None:
                names |= compile_rule(bonus.when).variables
    assert names == {
        "ball_z",
        "shot_kmh",
        "clock_s",
        "overtime",
        "equalizer",
        "winner",
        "time_to_goal_s",
        "score_diff",
        "victim_had_shot_within_1s",
        "attacker_z",
        "max_ball_z",
    }


# --- propriétés : l'évaluateur donne le même résultat qu'un calcul direct sur l'arbre ---


VARS_NUM = ["x", "y", "z"]
VARS_BOOL = ["p", "q"]

num_leaf = st.one_of(
    st.sampled_from(VARS_NUM).map(lambda v: (v, "var")),
    st.integers(-500, 500).map(lambda n: (str(n), "num")),
)


def numeric() -> st.SearchStrategy[tuple[str, str]]:
    return st.recursive(num_leaf, lambda inner: inner.map(lambda t: (f"abs({t[0]})", "abs")))


def _value(src: str, ctx: dict[str, float | bool]) -> float:
    if src.startswith("abs("):
        return abs(_value(src[4:-1], ctx))
    if src in ctx:
        v = ctx[src]
        assert not isinstance(v, bool)
        return v
    return float(src)


comparison = st.tuples(numeric(), st.sampled_from(["<", "<=", ">", ">=", "==", "!="]), numeric())


def boolean() -> st.SearchStrategy[tuple[str, object]]:
    leaf = st.one_of(
        st.sampled_from(VARS_BOOL).map(lambda v: (v, ("var", v))),
        comparison.map(lambda c: (f"{c[0][0]} {c[1]} {c[2][0]}", ("cmp", c[0][0], c[1], c[2][0]))),
    )

    def combine(
        inner: st.SearchStrategy[tuple[str, object]],
    ) -> st.SearchStrategy[tuple[str, object]]:
        return st.tuples(st.sampled_from(["and", "or"]), inner, inner).map(
            lambda t: (f"({t[1][0]}) {t[0]} ({t[2][0]})", (t[0], t[1][1], t[2][1]))
        )

    return st.recursive(leaf, combine, max_leaves=8)


def expected(tree: object, ctx: dict[str, float | bool]) -> bool:
    assert isinstance(tree, tuple)
    match tree[0]:
        case "var":
            return bool(ctx[tree[1]])
        case "cmp":
            a, op, b = _value(tree[1], ctx), tree[2], _value(tree[3], ctx)
            return {
                "<": a < b,
                "<=": a <= b,
                ">": a > b,
                ">=": a >= b,
                "==": a == b,
                "!=": a != b,
            }[op]
        case "and":
            return expected(tree[1], ctx) and expected(tree[2], ctx)
        case _:
            return expected(tree[1], ctx) or expected(tree[2], ctx)


contexts = st.fixed_dictionaries(
    {
        **{v: st.integers(-1000, 1000).map(float) for v in VARS_NUM},
        **{v: st.booleans() for v in VARS_BOOL},
    }
)


@given(boolean(), contexts)
def test_matches_reference(expr: tuple[str, object], ctx: dict[str, float | bool]) -> None:
    src, tree = expr
    assert compile_rule(src).evaluate(ctx) is expected(tree, ctx)


@given(st.text(max_size=60))
def test_never_crashes_on_garbage(src: str) -> None:
    """Un texte quelconque donne une règle ou une RuleError, jamais une autre exception."""
    try:
        rule = compile_rule(src)
    except RuleError:
        return
    ctx: dict[str, float | bool] = dict.fromkeys(rule.variables, 1.0)
    with contextlib.suppress(RuleError):
        rule.evaluate(ctx)
