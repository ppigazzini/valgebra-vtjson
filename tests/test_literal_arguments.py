"""Sweep: `Literal[...]`, by what it is given and by where it stands.

Axis: the argument -- a scalar, a float, a member of an enumeration by what its
class derives from, a container, a class, a construct, a callable, and an object
`Annotated` reads as metadata -- crossed with the place the form takes: alone, a
list's item, a record's field, a union's arm, under `complement` and `lax`, and
a mapping's key.

vtjson reads `Literal[a, b]` as `union(a, b)`, each argument a schema of its own.
The typing spec allows a constant alone there and valgebra reads one as that
constant, so an argument vtjson reads by a rule parts the two: a member of an
enumeration that is a list is a list of schemas in vtjson, and one that can be
called is called.

Both columns come from one builder, so a row cannot compare two schemas.
"""

from __future__ import annotations

import enum
import math
import re
from typing import TYPE_CHECKING, Any, Literal, NamedTuple

import annotated_types as at
import pytest
import vtjson as vt

import vtjson_compat as vg

if TYPE_CHECKING:
    from collections.abc import Callable


class _Ends(NamedTuple):
    low: object
    high: object


class _Plain(enum.Enum):
    ONE = 1
    TWO = "two"


class _Span(_Ends, enum.Enum):
    FIRST = (1, 2)
    KINDS = (int, str)


class _Listed(list, enum.Enum):
    KINDS = ((int,),)


class _Mapped(dict, enum.Enum):
    KINDS = ((("a", int),),)


class _Called(enum.Enum):
    THREE = 3

    def __call__(self, value: object) -> bool:
        return value == self.value


def _short(value: object) -> bool:
    """Admit a text of one character: a check that answers by its value alone."""
    return isinstance(value, str) and len(value) == 1


def _literal(*arguments: object) -> object:
    """Return `Literal` over ``arguments``, whatever they are."""
    return Literal[arguments]  # ty: ignore[invalid-type-form]


_PATTERN = re.compile("a+")

# A label, a builder run once per library, and the values that tell it apart. A
# value equal to a constant and of another type is the ledger's row, not one here.
ARGUMENTS: list[tuple[str, Callable[[Any], object], list[object]]] = [
    ("a text", lambda _: _literal("a", "b"), ["a", "b", "c", 1]),
    ("scalars", lambda _: _literal(7, None, b"ab"), [7, None, b"ab", 8, "ab"]),
    ("a float", lambda _: _literal(1.5), [1.5, math.nextafter(1.5, 2), 1.6, "a"]),
    ("a member", lambda _: _literal(_Plain.ONE), [_Plain.ONE, _Plain.TWO, 1]),
    (
        "a member that is a named tuple",
        lambda _: _literal(_Span.FIRST, None),
        [_Span.FIRST, _Span.KINDS, (1, 2), None],
    ),
    (
        "a member that is a named tuple of classes",
        lambda _: _literal(_Span.KINDS),
        [_Span.FIRST, _Span.KINDS, (1, "a")],
    ),
    (
        "a member that is a list",
        lambda _: _literal(_Listed.KINDS),
        [_Listed.KINDS, [1], [int]],
    ),
    (
        "a member that is a dict",
        lambda _: _literal(_Mapped.KINDS),
        [_Mapped.KINDS, {"a": 1}, {"a": int}],
    ),
    (
        "a member that is called",
        lambda _: _literal(_Called.THREE),
        [_Called.THREE, 3, 4],
    ),
    ("a list", lambda _: _literal([int]), [[1], ["a"], [int], 1]),
    (
        "a record",
        lambda _: _literal({"a": int}),
        [{"a": 1}, {"a": "x"}, {"a": 1, "b": 2}, {}],
    ),
    ("a tuple", lambda _: _literal((int, str), None), [(1, "a"), (1, 2), None]),
    ("a set", lambda _: _literal({int}), [{1}, {"a"}, set()]),
    ("a class", lambda _: _literal(int, _Plain), [1, _Plain.ONE, "a", int]),
    ("a generic", lambda _: _literal(list[int]), [[1], ["a"], 1]),
    ("a construct", lambda m: _literal(m.ge(0), "a"), [1, -1, "a", "b"]),
    ("a check", lambda _: _literal(_short), ["a", "ab", _short, 1]),
    (
        "a compiled pattern",
        lambda _: _literal(_PATTERN),
        [_PATTERN, re.compile("b"), "a"],
    ),
    ("a marker", lambda _: _literal(at.Ge(0)), [at.Ge(0), at.Ge(1), 1]),
]

# Each place takes the form and the value that reaches it there.
PLACES: list[
    tuple[str, Callable[[Any, object], object], Callable[[object], object]]
] = [
    ("alone", lambda _, form: form, lambda value: value),
    ("a list's item", lambda _, form: [form, ...], lambda value: [value]),
    ("a record's field", lambda _, form: {"k": form}, lambda value: {"k": value}),
    ("a union's arm", lambda m, form: m.union(form, bytes), lambda value: value),
    ("under complement", lambda m, form: m.complement(form), lambda value: value),
    ("under lax", lambda m, form: m.lax(form), lambda value: value),
]


def _accepts(module: Any, schema: object, value: object) -> bool:
    try:
        module.validate(schema, value)
    except module.ValidationError:
        return False
    return True


@pytest.mark.parametrize(
    ("put", "lift"), [p[1:] for p in PLACES], ids=[p[0] for p in PLACES]
)
@pytest.mark.parametrize(
    ("make", "values"), [a[1:] for a in ARGUMENTS], ids=[a[0] for a in ARGUMENTS]
)
def test_a_literal_is_the_union_of_its_arguments(
    make: Callable[[Any], object],
    values: list[object],
    put: Callable[[Any, object], object],
    lift: Callable[[object], object],
) -> None:
    """Every value reaches vtjson's decision, whatever the argument is."""
    reference, layer = put(vt, make(vt)), put(vg, make(vg))
    apart = [
        (value, told, decided)
        for value in map(lift, values)
        if (told := _accepts(vt, reference, value))
        != (decided := _accepts(vg, layer, value))
    ]
    assert not apart, f"(value, vtjson, layer): {apart}"


@pytest.mark.parametrize(
    ("argument", "mapping"),
    [
        ("a", {"a": 1}),
        (_Plain.ONE, {_Plain.ONE: 1}),
        (_Span.FIRST, {_Span.FIRST: 1}),
        (_Called.THREE, {3: 1}),
        (_PATTERN, {_PATTERN: 1}),
        (at.Ge(0), {at.Ge(0): 1}),
    ],
    ids=["a text", "a member", "a named tuple", "called", "a pattern", "a marker"],
)
def test_a_literal_key_is_a_clause_over_the_keys_it_matches(
    argument: object, mapping: dict[object, object]
) -> None:
    """A mapping keyed by a `Literal` decides as vtjson's does."""
    schema = {_literal(argument): int}
    refused = dict.fromkeys(mapping, "x")
    for value in (mapping, refused, {}, {"other": 1}):
        assert _accepts(vg, schema, value) == _accepts(vt, schema, value), value
