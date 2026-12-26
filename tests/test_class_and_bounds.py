"""Sweep: a builtin class met with bounds, which valgebra checks as one node.

Axis: the class, `int`, `float`, `str`, `bytes` and `bool`, crossed with each
bound, alone and two at a time, a bound the class has no order or no length for
among them; the two spellings of the meet, `intersect(int, ge(0))` and
`Annotated[int, ge(0)]`; and where it stands, alone, as an item of a list and as
a field. Every value is asked of vtjson and of the layer.

A value whose class orders itself is the ledger's row "A value with an order of
its own", and none is here.
"""

from __future__ import annotations

import itertools
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Annotated, Any

import pytest
import vtjson as vt

import vtjson_compat as vg

if TYPE_CHECKING:
    from collections.abc import Callable

_CLASSES = (int, float, str, bytes, bool)

_BOUNDS: dict[str, Callable[[Any], object]] = {
    "ge(0)": lambda m: m.ge(0),
    "gt(1.5)": lambda m: m.gt(1.5),
    "le(5)": lambda m: m.le(5),
    "lt(Fraction(7, 2))": lambda m: m.lt(Fraction(7, 2)),
    "interval(0, 5)": lambda m: m.interval(0, 5),
    "interval(0, 5, True, True)": lambda m: m.interval(0, 5, True, True),
    "interval(..., ...)": lambda m: m.interval(..., ...),
    "ge('a')": lambda m: m.ge("a"),
    "lt(b'b')": lambda m: m.lt(b"b"),
    "ge(nan)": lambda m: m.ge(float("nan")),
    "size(2)": lambda m: m.size(2),
    "size(1, 3)": lambda m: m.size(1, 3),
    "size(1, ...)": lambda m: m.size(1, ...),
}

_VALUES: tuple[object, ...] = (
    *(-1, 0, 1, 2, 3, 5, 6, 2**70, True, False),
    *(-2.5, 0.0, 1.5, 2.5, 5.0, float("nan"), float("inf")),
    *("", "a", "ab", "abc", "abcd", b"", b"a", b"ab", b"bcde"),
    *(None, [], [1], {}, {"a": 1}, (1, 2), Fraction(1, 2), Decimal(3)),
)

_MEETS = [
    *itertools.product(_CLASSES, [(bound,) for bound in _BOUNDS]),
    *itertools.product(_CLASSES, itertools.permutations(_BOUNDS, 2)),
]


def _admits(m: Any, compiled: object, value: object) -> bool:
    try:
        m.validate(compiled, value)
    except m.ValidationError:
        return False
    return True


def _decisions(m: Any, kind: type, bounds: tuple[str, ...]) -> list[list[bool]]:
    """Return what each spelling of the meet decides of each value, by place."""
    narrowing = [_BOUNDS[bound](m) for bound in bounds]
    meet = m.intersect(kind, *narrowing)
    places: list[tuple[object, Callable[[object], object]]] = [
        (meet, lambda value: value),
        (Annotated[(kind, *narrowing)], lambda value: value),  # ty: ignore[invalid-type-form]
        ([meet, ...], lambda value: [value]),
        ({"a": meet}, lambda value: {"a": value}),
    ]
    return [
        [_admits(m, compiled, put(value)) for value in _VALUES]
        for compiled, put in ((m.compile(schema), put) for schema, put in places)
    ]


@pytest.mark.parametrize("kind", _CLASSES)
@pytest.mark.parametrize("count", [1, 2], ids=["one bound", "two bounds"])
def test_a_class_and_its_bounds_decide_as_vtjson_does(kind: type, count: int) -> None:
    """One node or a meet, the decision is vtjson's wherever the schema stands."""
    apart = [
        (bounds, where, value)
        for met, bounds in _MEETS
        if met is kind and len(bounds) == count
        for where, (layer, vtjsons) in enumerate(
            zip(
                _decisions(vg, kind, bounds),
                _decisions(vt, kind, bounds),
                strict=True,
            )
        )
        for value, mine, its in zip(_VALUES, layer, vtjsons, strict=True)
        if mine != its
    ]
    assert not apart


@pytest.mark.parametrize(
    ("schema", "built"),
    [
        (vg.intersect(int, vg.ge(0)), "Annotated[int, Ge(0)]"),
        (Annotated[int, vg.ge(0)], "Annotated[int, Ge(0)]"),
        (vg.intersect(int, vg.ge(0), vg.lt(9)), "Annotated[int, Ge(0), Lt(9)]"),
        (
            vg.intersect(float, vg.interval(0, 1)),
            "Annotated[int | float, Ge(0), Le(1)]",
        ),
        (vg.intersect(str, vg.size(1, 3)), "Annotated[str, MinLen(1), MaxLen(3)]"),
        (vg.intersect(bytes, vg.size(1, ...)), "Annotated[bytes, MinLen(1)]"),
        (vg.intersect(bool, vg.ge(1)), "Annotated[bool, Ge(1)]"),
        ([vg.intersect(int, vg.ge(0)), ...], "list[Annotated[int, Ge(0)]]"),
    ],
)
def test_a_class_and_its_bounds_are_one_refinement(schema: object, built: str) -> None:
    """A list repeating the one node is checked by one loop."""
    assert repr(vg.compile(schema)) == built


@pytest.mark.parametrize(
    ("schema", "code"),
    [
        (vg.intersect(int, vg.size(1)), "int_type"),
        (vg.intersect(str, vg.size(3), vg.ge(0)), "string_type"),
        (vg.intersect(int, vg.ge(0), vg.regex("a")), "int_type"),
        (vg.intersect(vg.ge("a"), str), "string_type"),
        (vg.intersect(type(None), vg.ge(0)), "none_type"),
    ],
    ids=["no length", "no order", "another member", "the bound first", "None"],
)
def test_a_meet_valgebra_writes_as_no_one_refinement_stands(
    schema: object, code: str
) -> None:
    """Any other meet is built as written, and a value of no such class is told so."""
    assert repr(vg.compile(schema)).startswith("intersection(")
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(schema, 2.5)
    assert refused.value.code == code


def test_a_class_alone_and_an_empty_meet_are_what_they_were() -> None:
    """No bound narrows a class met with nothing, and no member is every value."""
    assert repr(vg.compile(vg.intersect(int))) == "int"
    assert repr(vg.compile(vg.intersect(int, vg.interval(..., ...)))) == "int"
    assert repr(vg.compile(vg.intersect())) == "anything"
