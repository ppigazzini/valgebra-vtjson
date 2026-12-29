"""The valgebra names the rest of the package uses, under the names it uses.

Everything here comes from the ``valgebra`` package, never from the
``valgebra._valgebra`` extension module underneath it: what that module exports
is an implementation detail, while ``valgebra.__all__`` is the surface valgebra
supports. The aliases exist so the translator and the constructs read in vtjson's
vocabulary — ``intersect`` rather than ``intersection``, a ``validator`` builder
rather than a class — and nothing else in the package imports valgebra directly.

A bound reaches valgebra as an ``annotated_types`` marker, the one constraint
vocabulary valgebra reads: a marker of any other class is metadata it ignores,
whatever attributes it carries, so ``refined`` is where every bound is built.
"""

import functools
from collections.abc import Mapping
from typing import Any

import annotated_types as at
from valgebra import (
    Regex,
    ValidationError,
    anything,
    complement,
    instance_of,
    nothing,
    recursive,
    union,
)
from valgebra import (
    Validator as CompiledValidator,
)
from valgebra import (
    intersection as intersect,
)

__all__ = [
    "CompiledValidator",
    "ValidationError",
    "annotated",
    "anything",
    "complement",
    "cond",
    "fixed_sequence",
    "ifthen",
    "instance_of",
    "intersect",
    "markers",
    "nothing",
    "pattern",
    "recursive",
    "refined",
    "union",
    "validator",
]


def validator(spec: object) -> CompiledValidator:
    """Compile a schema spec into a validator (the old ``validator`` builder)."""
    return CompiledValidator(spec)


class _Annotated:
    """`Annotated[base, *markers]`, by the two attributes the form is read by.

    `typing` documents both names and valgebra asks for nothing else of the form.
    Subscripting `Annotated` costs several times the validator read from it, once
    for every predicate and bound a schema holds.
    """

    __slots__ = ("__metadata__", "__origin__")

    def __init__(self, base: object, markers: tuple[object, ...]) -> None:
        self.__origin__ = base
        self.__metadata__ = markers


def annotated(base: object, *markers: object) -> CompiledValidator:
    """Build a validator for the values of ``base`` every one of ``markers`` admits."""
    return CompiledValidator(_Annotated(base, markers))


# The marker each bound is written as, by the name vtjson's constructs give it.
_BOUNDS = {
    "ge": at.Ge,
    "gt": at.Gt,
    "le": at.Le,
    "lt": at.Lt,
    "min_length": at.MinLen,
    "max_length": at.MaxLen,
}


def markers(bounds: Mapping[str, Any]) -> tuple[object, ...]:
    """Write each bound as its ``annotated_types`` marker, ``ge=0`` as ``Ge(0)``.

    valgebra reads constraints off that vocabulary alone. A bound arrives already
    checked by the construct that names it, which is why it is typed loosely here
    and strictly nowhere else.
    """
    return tuple([_BOUNDS[name](value) for name, value in bounds.items()])


def pattern(regex: str) -> CompiledValidator:
    """Build a validator for the text ``regex`` matches whole, by valgebra's engine.

    Its dialect is not `re`'s, so this is for a pattern of the layer's own, which the
    two read alike, and never for a caller's.
    """
    return annotated(str, Regex(regex))


def refined(narrowing: tuple[object, ...]) -> CompiledValidator:
    """Build a validator for ``object`` narrowed by each marker of ``narrowing``.

    No marker at all is ``object`` itself, which `Annotated` cannot spell.
    """
    return annotated(object, *narrowing) if narrowing else anything


@functools.lru_cache(maxsize=64)
def _exactly(count: int) -> tuple[object, ...]:
    """Return the bounds of a list of ``count`` items.

    `Len(count, count)` says the same, and valgebra iterates it for these two, which
    costs as much as the rest of the list.
    """
    return at.MinLen(count), at.MaxLen(count)


# How many positions of one validator are read faster as one list under a bound.
_MANY = 3


def fixed_sequence(*elements: object) -> CompiledValidator:
    """Build a fixed-length list validator, matched positionally element by element.

    valgebra reads a multi-element list literal as a fixed-length positional list,
    but a single-element ``[T]`` as a *homogeneous* list, so a one-element fixed
    sequence is expressed as a homogeneous list pinned to length one. So is a
    longer one that holds the same validator at each position: the walk reads its
    items in one loop. A builtin class is no validator, and is read as fast where
    it stands.
    """
    count = len(elements)
    if count == 1 or (
        count >= _MANY
        and type(elements[0]) is CompiledValidator
        and len(set(map(id, elements))) == 1
    ):
        return annotated([elements[0], ...], *_exactly(count))
    return CompiledValidator(list(elements))


def ifthen(
    condition: object,
    then: object,
    otherwise: object = anything,
) -> CompiledValidator:
    """Require ``then`` when a value matches ``condition``, else ``otherwise``.

    Denotation ``(condition and then) or ((not condition) and otherwise)``:
    valgebra's conditional recipe, ``implies``, under vtjson's name. With the
    default ``otherwise`` this is "condition implies then", the same set as
    ``(not condition) or then``, which asks the condition once of every value.
    """
    if otherwise is anything:
        return union(complement(condition), then)
    return union(
        intersect(condition, then),
        intersect(complement(condition), otherwise),
    )


def cond(
    *cases: tuple[object, object],
    default: object = anything,
) -> CompiledValidator:
    """Select the ``then`` of the first matching ``(condition, then)`` case.

    Nests :func:`ifthen` from the last case inward, so the earliest matching case
    wins; an unmatched value must satisfy ``default``. It is valgebra's
    first-matching-case recipe, under vtjson's name.
    """
    result = default
    for condition, then in reversed(cases):
        result = ifthen(condition, then, result)
    return CompiledValidator(result)
