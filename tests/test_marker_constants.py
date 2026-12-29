"""An object `Annotated` reads as metadata is a constant where a schema goes.

vtjson has no rule for a marker of `annotated_types` or a compiled pattern, so it
compares a value with one, as with any other object. valgebra refuses one written
where a schema goes, since each narrows a type inside `Annotated`, and holds it
under `Literal`.
"""

from __future__ import annotations

import re
from typing import Any

import annotated_types as at
import pytest
import vtjson as vt

import vtjson_compat as vg


def _accepts(module: Any, schema: object, value: object) -> bool:
    try:
        module.validate(schema, value)
    except module.ValidationError:
        return False
    return True


@pytest.mark.parametrize(
    "marker",
    [
        re.compile("a+"),
        re.compile(b"a+"),
        at.Ge(0),
        at.Interval(ge=0),
        at.Len(1),
        at.MultipleOf(2),
        at.Predicate(str.isdigit),
    ],
    ids=lambda marker: type(marker).__name__,
)
def test_a_marker_written_as_a_schema_is_a_constant(marker: object) -> None:
    """Each decides as in vtjson, alone and as a key, and is named as a literal.

    A refusal that names one tells that valgebra decides it, with no Python asked.
    """
    for value in (marker, "a", 1):
        assert _accepts(vg, marker, value) == _accepts(vt, marker, value), value
        assert _accepts(vg, {marker: int}, {value: 1}) == _accepts(
            vt, {marker: int}, {value: 1}
        ), value
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(marker, 1)
    assert refused.value.errors[0]["code"] == "literal_error"
    assert refused.value.errors[0]["expected"] == f"the literal {marker!r}"


class _Unhashed:
    """A bound that orders and compares, and raises where it is hashed."""

    def __ge__(self, other: object) -> bool:
        return True

    def __hash__(self) -> int:
        msg = "not hashed"
        raise RuntimeError(msg)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Unhashed)


def test_a_marker_that_will_not_hash_is_a_constant_too() -> None:
    """`Literal` hashes what it is given, and vtjson only compares it."""
    marker = at.Ge(_Unhashed())
    for value in (marker, at.Ge(_Unhashed()), at.Ge(0), 1):
        assert _accepts(vg, marker, value) == _accepts(vt, marker, value), value
