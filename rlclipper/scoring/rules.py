"""Évaluateur sûr des expressions `when` de scoring.yaml (variables nommées, comparaisons,
and/or/abs). JAMAIS eval. Specs : « scoring.yaml ».

Grammaire (mots-clés en minuscules) :

    expr    := and_ ("or" and_)*
    and_    := cmp ("and" cmp)*
    cmp     := atom (("<" | "<=" | ">" | ">=" | "==" | "!=") atom)?
    atom    := NOMBRE | "-" NOMBRE | NOM | "true" | "false"
             | "abs" "(" expr ")" | "(" expr ")"

Une variable seule vaut vrai/faux (ex. `overtime`). Les valeurs viennent du contexte de
l'action (dict nom -> nombre ou booléen). Une variable absente du contexte est une erreur :
le barème et la détection doivent rester d'accord sur les noms.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import NoReturn

Value = float | bool
Context = Mapping[str, Value]


class RuleError(ValueError):
    """Expression invalide, ou variable absente du contexte."""


_TOKEN = re.compile(
    r"\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_][A-Za-z0-9_]*)|(?P<op><=|>=|==|!=|[<>()\-]))"
)
_KEYWORDS = {"and", "or", "abs", "true", "false"}
_COMPARE = {"<", "<=", ">", ">=", "==", "!="}


@dataclass(frozen=True)
class _Tok:
    kind: str  # num | name | op | end
    text: str
    pos: int


def _tokenize(src: str) -> list[_Tok]:
    toks: list[_Tok] = []
    pos = 0
    while pos < len(src):
        if src[pos:].strip() == "":
            break
        m = _TOKEN.match(src, pos)
        if m is None or m.lastgroup is None:
            bad = len(src[pos:]) - len(src[pos:].lstrip()) + pos
            raise RuleError(f"caractère inattendu {src[bad]!r} en position {bad} : {src!r}")
        toks.append(_Tok(m.lastgroup, m.group(m.lastgroup), m.start(m.lastgroup)))
        pos = m.end()
    toks.append(_Tok("end", "", len(src)))
    return toks


# Arbre de syntaxe : petites classes immuables, évaluées par _eval.
@dataclass(frozen=True)
class _Const:
    value: Value


@dataclass(frozen=True)
class _Var:
    name: str


@dataclass(frozen=True)
class _Abs:
    inner: Node


@dataclass(frozen=True)
class _Cmp:
    op: str
    left: Node
    right: Node


@dataclass(frozen=True)
class _BoolOp:
    op: str  # and | or
    items: tuple[Node, ...]


Node = _Const | _Var | _Abs | _Cmp | _BoolOp
MAX_DEPTH = 16  # parenthèses / abs imbriqués


class _Parser:
    def __init__(self, src: str) -> None:
        self.src = src
        self.toks = _tokenize(src)
        self.i = 0
        self.depth = 0

    def peek(self) -> _Tok:
        return self.toks[self.i]

    def take(self) -> _Tok:
        tok = self.toks[self.i]
        self.i += 1
        return tok

    def expect(self, text: str) -> None:
        tok = self.take()
        if tok.text != text:
            self.fail(tok, f"« {text} » attendu")

    def fail(self, tok: _Tok, what: str) -> NoReturn:
        found = tok.text or "fin de l'expression"
        raise RuleError(f"{what}, trouvé « {found} » en position {tok.pos} : {self.src!r}")

    def parse(self) -> Node:
        node = self.expr()
        if self.peek().kind != "end":
            self.fail(self.peek(), "opérateur attendu")
        return node

    def expr(self) -> Node:
        items = [self.and_()]
        while self.peek().text == "or":
            self.take()
            items.append(self.and_())
        return items[0] if len(items) == 1 else _BoolOp("or", tuple(items))

    def and_(self) -> Node:
        items = [self.cmp()]
        while self.peek().text == "and":
            self.take()
            items.append(self.cmp())
        return items[0] if len(items) == 1 else _BoolOp("and", tuple(items))

    def cmp(self) -> Node:
        left = self.atom()
        if self.peek().text in _COMPARE:
            op = self.take().text
            return _Cmp(op, left, self.atom())
        return left

    def nested(self, tok: _Tok) -> Node:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.fail(tok, f"imbrication trop profonde ({MAX_DEPTH} niveaux au plus)")
        inner = self.expr()
        self.expect(")")
        self.depth -= 1
        return inner

    def atom(self) -> Node:
        tok = self.take()
        if tok.kind == "num":
            return _Const(float(tok.text))
        if tok.text == "-" and self.peek().kind == "num":
            return _Const(-float(self.take().text))
        if tok.text in ("true", "false"):
            return _Const(tok.text == "true")
        if tok.text == "abs":
            self.expect("(")
            return _Abs(self.nested(tok))
        if tok.text == "(":
            return self.nested(tok)
        if tok.kind == "name" and tok.text not in _KEYWORDS:
            return _Var(tok.text)
        self.fail(tok, "valeur attendue")


def _number(v: Value, what: str) -> float:
    if isinstance(v, bool):
        raise RuleError(f"{what} attend un nombre, pas un booléen")
    return v


def _eval(node: Node, ctx: Context) -> Value:
    match node:
        case _Const(value):
            return value
        case _Var(name):
            if name not in ctx:
                raise RuleError(f"variable inconnue dans le contexte : {name}")
            return ctx[name]
        case _Abs(inner):
            return abs(_number(_eval(inner, ctx), "abs()"))
        case _Cmp(op, left, right):
            a, b = _eval(left, ctx), _eval(right, ctx)
            if op == "==":
                return a == b
            if op == "!=":
                return a != b
            x, y = _number(a, f"« {op} »"), _number(b, f"« {op} »")
            return {"<": x < y, "<=": x <= y, ">": x > y, ">=": x >= y}[op]
        case _BoolOp("and", items):
            return all(bool(_eval(n, ctx)) for n in items)
        case _BoolOp(_, items):
            return any(bool(_eval(n, ctx)) for n in items)


def _variables(node: Node) -> frozenset[str]:
    match node:
        case _Var(name):
            return frozenset({name})
        case _Abs(inner):
            return _variables(inner)
        case _Cmp(_, left, right):
            return _variables(left) | _variables(right)
        case _BoolOp(_, items):
            return frozenset().union(*(_variables(n) for n in items))
        case _:
            return frozenset()


@dataclass(frozen=True)
class Rule:
    """Expression `when` compilée une fois, évaluée pour chaque action."""

    source: str
    _tree: Node = field(repr=False)

    @property
    def variables(self) -> frozenset[str]:
        return _variables(self._tree)

    def evaluate(self, ctx: Context) -> bool:
        return bool(_eval(self._tree, ctx))


def compile_rule(source: str) -> Rule:
    if len(source) > 500:
        raise RuleError("expression trop longue (500 caractères au plus)")
    return Rule(source, _Parser(source).parse())
