"""Sweep: a caller's check, by where it sits beside the parts of a schema.

Axis: the place a check takes -- alone, an arm of a `union`, a member of an
`intersect`, the condition or a branch of `ifthen` and `cond`, a record's
field, a list's item, a mapping's value, its key clause, or the items of a list
beside another list -- crossed with what stands beside it: a kind, a bound, a
pattern, `div`, `close_to` or another check, each on both sides, and the three
ways the layer is asked, `validate`, `is_valid` and `safe_cast`.

A check that answers by its value alone decides alike in both libraries
wherever it sits. How often it runs is not the same: vtjson asks a schema's
parts in the order written, and valgebra's walk asks what runs no Python
first, so the count is the ledger's row "How often a check runs", whose cases
`tests/test_ledger_claims.py` holds.

Both columns come from one builder, so a row cannot compare two schemas.
"""

from __future__ import annotations

import itertools
from typing import TYPE_CHECKING, Any

import pytest
import vtjson as vt

import vtjson_compat as vg

if TYPE_CHECKING:
    from collections.abc import Callable


def _even(value: object) -> bool:
    """Admit an even integer: a check that answers by its value alone."""
    return type(value) is int and value % 2 == 0


_BESIDE: dict[str, Callable[[Any], object]] = {
    "a kind": lambda _: int,
    "another kind": lambda _: str,
    "a pattern": lambda m: m.regex("a+"),
    "div": lambda m: m.div(3),
    "a bound": lambda m: m.ge(0),
    "close_to": lambda m: m.close_to(1.0),
    "another check": lambda _: lambda value: value == "a",
}

_SHAPES: dict[str, Callable[[Any], object]] = {
    "alone": lambda _: _even,
    "in a complement": lambda m: m.complement(_even),
    "the condition of ifthen": lambda m: m.ifthen(_even, int),
    "the condition of ifthen with an else": lambda m: m.ifthen(_even, int, str),
    "the branch of ifthen": lambda m: m.ifthen(int, _even),
    "the branch of ifthen with an else": lambda m: m.ifthen(int, _even, str),
    "a condition of cond": lambda m: m.cond((_even, int), (int, str)),
    "a record's field": lambda _: {"a": _even, "b": int},
    "a list's item": lambda _: [_even, ...],
    "a fixed list's item": lambda _: [_even, int],
    "a mapping's value": lambda _: {str: _even},
    "a key clause": lambda _: {_even: int},
    "the items of a union's arm": lambda m: m.union([_even, ...], [int, ...]),
    "the items of an intersect's member": lambda m: m.intersect(
        [_even, ...], [int, ...]
    ),
}
_PLACES: dict[str, Callable[[Any, object], object]] = {
    "a union's first arm": lambda m, part: m.union(_even, part),
    "a union's last arm": lambda m, part: m.union(part, _even),
    "an intersect's first member": lambda m, part: m.intersect(_even, part),
    "an intersect's last member": lambda m, part: m.intersect(part, _even),
}
for (_place, _put), (_name, _part) in itertools.product(
    _PLACES.items(), _BESIDE.items()
):
    _SHAPES[f"{_place}, beside {_name}"] = lambda m, put=_put, part=_part: put(
        m, part(m)
    )

_VALUES: list[object] = [
    2, 3, -3, 0, True, 1.0, None, "a", "aa", "b",
    {"a": 2, "b": 1}, {"a": 3, "b": 1}, {"a": 2, "b": "x"}, {"a": 3, "b": "x"},
    [2, 4], [2, 3], [3, "x"], [2, 1], {"k": 2}, {"k": 3}, {2: 1}, {3: 1}, {2: "x"},
]  # fmt: skip


def _accepts(check: Callable[[], object]) -> bool:
    try:
        check()
    except (vt.ValidationError, vg.ValidationError):
        return False
    return True


@pytest.mark.parametrize("make", list(_SHAPES.values()), ids=list(_SHAPES))
def test_a_check_decides_alike_wherever_it_sits(
    make: Callable[[Any], object],
) -> None:
    """Each way of asking the layer reaches vtjson's decision on every value."""
    reference, layer = make(vt), make(vg)
    compiled = vg.compile(layer)
    apart = []
    for value in _VALUES:
        expected = _accepts(lambda value=value: vt.validate(reference, value))
        decided = (
            _accepts(lambda value=value: vg.validate(layer, value)),
            compiled.is_valid(value),
            _accepts(lambda value=value: vg.safe_cast(layer, value)),
        )
        if decided != (expected,) * 3:
            apart.append((value, expected, decided))
    assert not apart, f"vtjson, then validate, is_valid and safe_cast: {apart}"
