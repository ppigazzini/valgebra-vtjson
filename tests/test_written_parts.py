"""A constant or a builtin class reads alike at every place a schema holds one.

The layer hands valgebra a constant and a builtin class as they are written, where
it hands it the validator of any other part. valgebra reads some of them by rules
of its own that depend on the place: a string in `tuple["a"]` or `list["a"]` is a
forward reference, and `float` refuses an int vtjson admits. So the parts are swept
against the places, in each mode, over values that tell one part from another.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

import pytest
import vtjson as vt

import vtjson_compat as vg

if TYPE_CHECKING:
    from collections.abc import Callable

PARTS: list[object] = [
    int,
    str,
    bool,
    bytes,
    float,
    None,
    type(None),
    "a",
    "int",
    "a?",
    7,
    True,
    b"ab",
    1.5,
]

# What tells the parts apart. A value equal to a constant and of another type is a
# row of the ledger, so no value here is one: no `7.0` beside `7`.
VALUES: list[object] = [
    0,
    7,
    True,
    1.5,
    math.nextafter(1.5, 2),
    2.5,
    "a",
    "int",
    "a?",
    b"ab",
    None,
    int,
]

# Each place takes the library and the part, and the value that reaches it there.
PLACES: dict[str, tuple[Callable[[Any, Any], object], Callable[[object], object]]] = {
    "alone": (lambda _, part: part, lambda value: value),
    "the one item": (lambda _, part: [part], lambda value: [value]),
    "an item of two": (lambda _, part: [part, str], lambda value: [value, "x"]),
    "each item of three": (lambda _, part: [part] * 3, lambda value: [value] * 3),
    "three items of four": (lambda _, part: [part] * 4, lambda value: [value] * 3),
    "four items of three": (lambda _, part: [part] * 3, lambda value: [value] * 4),
    "an item of three": (
        lambda _, part: [part, part, str],
        lambda value: [value, value, "x"],
    ),
    "a repeated item": (lambda _, part: [part, ...], lambda value: [value, value]),
    "a repeat after one": (
        lambda _, part: [str, part, ...],
        lambda value: ["x", value, value],
    ),
    "the one place of a tuple": (lambda _, part: (part,), lambda value: (value,)),
    "a place of two": (lambda _, part: (part, str), lambda value: (value, "x")),
    "a repeated place": (lambda _, part: (part, ...), lambda value: (value, value)),
    "a member of a set": (lambda _, part: {part}, lambda value: {value}),
    "a field": (lambda _, part: {"k": part}, lambda value: {"k": value}),
    "an optional field": (lambda _, part: {"k?": part}, lambda value: {"k": value}),
    "a clause": (lambda _, part: {str: part}, lambda value: {"k": value}),
    "a field beside a clause": (
        lambda _, part: {"k": part, int: str},
        lambda value: {"k": value},
    ),
    "a field a clause claims": (
        lambda _, part: {"k": part, str: bytes},
        lambda value: {"k": value},
    ),
    "a clause by a pattern": (
        lambda m, part: {m.regex("k+"): part},
        lambda value: {"k": value},
    ),
    "a field beside a pattern": (
        lambda m, part: {m.regex("j+"): int, "k": part},
        lambda value: {"k": value, "j": 1},
    ),
    "an arm": (lambda m, part: m.union(part, bytes), lambda value: value),
}


def _accepts(module: Any, schema: object, value: object, *, strict: bool) -> bool:
    try:
        module.validate(schema, value, strict=strict)
    except module.ValidationError:
        return False
    return True


@pytest.mark.parametrize("part", PARTS, ids=repr)
@pytest.mark.parametrize(("put", "lift"), PLACES.values(), ids=PLACES)
def test_a_part_reads_as_vtjson_reads_it_at_each_place(
    put: Callable[[Any, Any], object], lift: Callable[[object], object], part: object
) -> None:
    """Every value reaches vtjson's decision in both modes, whatever the place."""
    reference, layer = put(vt, part), put(vg, part)
    apart = [
        (value, strict, told, decided)
        for value in map(lift, VALUES)
        for strict in (True, False)
        if (told := _accepts(vt, reference, value, strict=strict))
        != (decided := _accepts(vg, layer, value, strict=strict))
    ]
    assert not apart, f"(value, strict, vtjson, layer): {apart}"
