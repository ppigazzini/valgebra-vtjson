"""The vtjson combinators, refinements, modifiers, predicates, and wrappers.

Each mirrors a vtjson construct on top of the valgebra algebra. The dict
modifiers, structural checks, and numeric/sequence predicates are expressed as
predicates over any value (valgebra's documented slow path), so the
accept/reject decision matches vtjson; a predicate returns False on a type it
cannot handle, mirroring vtjson's reject.
"""

import math
import operator
import sys
from collections.abc import Callable, Iterable, Mapping, Sized
from types import EllipsisType
from typing import Any

from ._translate import (
    SchemaError,
    _annotated,
    _attributes_match,
    _bound,
    _deferred,
    _integer,
    _named,
    _needs_arguments,
    _nullary,
    _number,
    _predicate,
    _read_key,
    _structural,
    _text,
    _this_construct,
    _translate,
    _translated_for_a_call,
    _wrapper_class,
    optional_key,
)
from ._valgebra_api import (
    CompiledValidator,
    ValidationError,
    anything,
    nothing,
    refined,
)
from ._valgebra_api import (
    complement as _complement,
)
from ._valgebra_api import cond as _derived_cond
from ._valgebra_api import ifthen as _derived_ifthen
from ._valgebra_api import (
    intersect as _intersect,
)
from ._valgebra_api import (
    union as _union,
)
from ._valgebra_api import (
    validator as _validator,
)

# What vtjson asks of a bound and a value, in that order.
_ASKED: dict[str, Callable[[Any, Any], bool]] = {
    "gt": operator.lt,
    "ge": operator.le,
    "lt": operator.gt,
    "le": operator.ge,
}


# The builtins whose subclasses valgebra's walk reads by the value they store.
_STORED = (int, float, str, bytes)


def _reads_its_own_order(bound: object) -> bool:
    """Whether ``bound`` is a subclass of a builtin, rather than the builtin."""
    return isinstance(bound, _STORED) and type(bound) not in _STORED


def _ordered(**bounds: object) -> CompiledValidator:
    """Build the values each bound orders, whichever bound valgebra refuses.

    valgebra refuses a bound that orders no value, `nan`, when it is built. vtjson
    takes it, and every comparison with it answers false, so a refusal let out
    here would raise where vtjson decides. valgebra's walk also reads a bound
    written in a subclass of a builtin as the value it stores, where vtjson asks
    the subclass's own comparison. The predicate asks vtjson's question.
    """

    def check(obj: object) -> bool:
        try:
            return all(_ASKED[name](bound, obj) for name, bound in bounds.items())
        except Exception:  # noqa: BLE001  (vtjson reads a raise as a failure)
            return False

    if any(_reads_its_own_order(bound) for bound in bounds.values()):
        return _predicate(check, _this_construct())
    try:
        return refined(**bounds)
    except ValueError:
        return _predicate(check, _this_construct())


@_needs_arguments
def gt(lb: object) -> CompiledValidator:
    """Values strictly greater than ``lb``."""
    return _ordered(gt=_bound(lb, "lower"))


@_needs_arguments
def ge(lb: object) -> CompiledValidator:
    """Values greater than or equal to ``lb``."""
    return _ordered(ge=_bound(lb, "lower"))


@_needs_arguments
def lt(ub: object) -> CompiledValidator:
    """Values strictly less than ``ub``."""
    return _ordered(lt=_bound(ub, "upper"))


@_needs_arguments
def le(ub: object) -> CompiledValidator:
    """Values less than or equal to ``ub``."""
    return _ordered(le=_bound(ub, "upper"))


@_needs_arguments
def interval(
    lb: object,
    ub: object,
    strict_lb: bool = False,  # noqa: FBT001, FBT002
    strict_ub: bool = False,  # noqa: FBT001, FBT002
) -> CompiledValidator:
    """Values in the interval between ``lb`` and ``ub``.

    Following vtjson, ``...`` on either end means that end is unbounded, so the
    bound is omitted rather than compared against the sentinel.
    """
    bounds: dict[str, object] = {}
    if lb is not Ellipsis:
        bounds["gt" if strict_lb else "ge"] = _bound(lb, "lower")
    if ub is not Ellipsis:
        bounds["lt" if strict_ub else "le"] = _bound(ub, "upper")
    if lb is not Ellipsis and ub is not Ellipsis:
        # Two ends each orderable against themselves can still be unorderable
        # against each other, and an interval whose ends cannot be compared
        # denotes no set of values.
        try:
            _ = lb <= ub  # ty: ignore[unsupported-operator]
        except Exception as exc:
            msg = f"the bounds {lb!r} and {ub!r} do not support comparison"
            raise SchemaError(msg) from exc
    return _ordered(**bounds)


def _sized_by_its_own_order(low: int, high: int | None) -> CompiledValidator:
    """Build the sized values whose length each end orders, by the end's own order.

    vtjson compares a length with each end as it compares any value with any
    bound, so an end in a subclass of `int` is asked its own comparison.
    """
    ends = {"ge": low} if high is None else {"ge": low, "le": high}

    def check(obj: object) -> bool:
        if not isinstance(obj, Sized):
            return False
        try:
            return all(_ASKED[name](end, len(obj)) for name, end in ends.items())
        except Exception:  # noqa: BLE001  (vtjson reads a raise as a failure)
            return False

    return _predicate(check, _this_construct())


@_needs_arguments
def size(lb: int, ub: int | EllipsisType | None = None) -> CompiledValidator:
    """Values whose ``len`` is bounded by ``lb`` and ``ub``.

    Following vtjson: a missing ``ub`` means exactly ``lb``, and ``ub`` of
    ``...`` means unbounded above.
    """
    low = _integer(lb, "lower size bound")
    if low < 0:
        msg = f"the lower size bound {low} is smaller than 0"
        raise SchemaError(msg)
    high: int | None = None
    if ub is None:
        high = low
    elif ub is not Ellipsis:
        high = _integer(ub, "upper size bound")
        if high < low:
            msg = f"the lower size bound {low} is bigger than the upper bound {high}"
            raise SchemaError(msg)
    if _reads_its_own_order(low) or _reads_its_own_order(high):
        return _sized_by_its_own_order(low, high)
    # `len` answers at most `sys.maxsize`, and valgebra refuses a bound past it
    # as one no value has. vtjson compares the length with each end all the
    # same, so a lower end past it admits nothing and an upper one bounds nothing.
    if low > sys.maxsize:
        return nothing
    bounds: dict[str, object] = {"min_length": low}
    if high is not None and high <= sys.maxsize:
        bounds["max_length"] = high
    return refined(**bounds)


@_wrapper_class
def union(*schemas: object) -> CompiledValidator:
    """Return the union of the given schemas (a value matching any of them)."""
    return _deferred(
        lambda *, open_records: _union(
            *(_translate(s, open_records=open_records) for s in schemas)
        )
    )


@_wrapper_class
def intersect(*schemas: object) -> CompiledValidator:
    """Return the intersection of the given schemas (matching all of them)."""
    return _deferred(
        lambda *, open_records: _intersect(
            *(_translate(s, open_records=open_records) for s in schemas)
        )
    )


@_wrapper_class
def complement(schema: object) -> CompiledValidator:
    """Return the complement of the given schema (a value not matching it)."""
    return _deferred(
        lambda *, open_records: _complement(
            _translate(schema, open_records=open_records)
        )
    )


@_wrapper_class
def ifthen(
    if_schema: object,
    then_schema: object,
    else_schema: object = None,
) -> CompiledValidator:
    """Require ``then_schema`` when a value matches ``if_schema``.

    Following vtjson, ``else_schema=None`` means there is no else-branch, so a
    value outside ``if_schema`` is admitted. Translating the ``None`` instead
    would demand the value *be* ``None``, inverting the construct.
    """
    if else_schema is None:
        else_schema = anything
    return _deferred(
        lambda *, open_records: _derived_ifthen(
            _translate(if_schema, open_records=open_records),
            _translate(then_schema, open_records=open_records),
            _translate(else_schema, open_records=open_records),
        )
    )


@_wrapper_class
def cond(*args: tuple[object, object]) -> CompiledValidator:
    """Select the ``then`` of the first matching ``(condition, then)`` case.

    vtjson has no default clause; a trailing ``(anything, then)`` case is how
    one is written, and an unmatched value is admitted.
    """
    for case in args:
        if not isinstance(case, tuple) or len(case) != 2:  # noqa: PLR2004
            msg = f"the case {case!r} is not a tuple of length two"
            raise SchemaError(msg)
    return _deferred(
        lambda *, open_records: _derived_cond(
            *(
                (
                    _translate(condition, open_records=open_records),
                    _translate(then, open_records=open_records),
                )
                for condition, then in args
            )
        )
    )


@_nullary
def float_() -> CompiledValidator:
    """Return the floats-only set (vtjson's ``float_``)."""
    return _validator(float)


@_nullary
def number() -> CompiledValidator:
    """Return the ints and the floats (vtjson's ``number``).

    vtjson's `number` is a deprecated alias for its `float` schema, which admits
    both, so the union matches its meaning exactly. valgebra keeps `float_` for
    the floats-only set.
    """
    return _union(_validator(int), _validator(float))


def _present(candidates: tuple[object, ...], obj: object) -> int | None:
    """Count how many candidates are keys of ``obj``, or ``None`` if it has none.

    The dict-key modifiers constrain a mapping. A value that is not one has no
    keys to count, which is a different answer from a count of zero: vtjson
    rejects it whatever the modifier's threshold is, so the two must not share
    an encoding.
    """
    if not isinstance(obj, Mapping):
        return None
    try:
        return sum(1 for k in candidates if k in obj)
    except Exception:  # noqa: BLE001  (a mapping that cannot answer has no such key)
        return None


def _counted(
    candidates: tuple[object, ...], obj: object, accept: Callable[[int], bool]
) -> bool:
    """Whether ``obj`` is a mapping whose count of ``candidates`` ``accept``s."""
    present = _present(candidates, obj)
    return present is not None and accept(present)


@_nullary
def keys(*required: object) -> CompiledValidator:
    """Require every listed key to be present."""
    return _predicate(
        lambda obj: _counted(required, obj, lambda n: n == len(required)),
        _this_construct(),
    )


@_nullary
def one_of(*candidates: object) -> CompiledValidator:
    """Require exactly one of the listed keys to be present."""
    return _predicate(
        lambda obj: _counted(candidates, obj, lambda n: n == 1), _this_construct()
    )


@_nullary
def at_least_one_of(*candidates: object) -> CompiledValidator:
    """Require at least one of the listed keys to be present."""
    return _predicate(
        lambda obj: _counted(candidates, obj, lambda n: n >= 1), _this_construct()
    )


@_nullary
def at_most_one_of(*candidates: object) -> CompiledValidator:
    """Require at most one of the listed keys to be present."""
    return _predicate(
        lambda obj: _counted(candidates, obj, lambda n: n <= 1), _this_construct()
    )


@_nullary
def unique() -> CompiledValidator:
    """Require all elements of an iterable to be distinct."""

    def check(obj: object) -> bool:
        return _all_distinct(obj)

    return _predicate(check, _this_construct())


def _all_distinct(obj: object) -> bool:
    """Whether no item of ``obj`` repeats, asked as vtjson asks it.

    vtjson compares sizes where the items hash, and otherwise looks each item up
    in a list of those before it. `in` answers by identity before `==`, so one
    `nan` held twice repeats and two do not.
    """
    if not isinstance(obj, Iterable):
        return False
    try:
        if isinstance(obj, Sized) and len({*obj}) == len(obj):
            return True
    except Exception:  # noqa: BLE001, S110  (hashing is an optimization, not the answer)
        pass
    seen: list[object] = []
    try:
        for item in obj:
            if item in seen:
                return False
            seen.append(item)
    except Exception:  # noqa: BLE001  (an iterable that cannot answer is refused)
        return False
    return True


@_needs_arguments
def div(divisor: int, remainder: int = 0, name: str | None = None) -> CompiledValidator:
    """Require an ``int`` with ``value % divisor == remainder`` (floats reject)."""
    del name  # the construct's name, which the decorator gives it, as vtjson does
    _integer(divisor, "divisor")
    _integer(remainder, "remainder")
    if divisor == 0:
        msg = "the divisor cannot be zero"
        raise SchemaError(msg)

    # Keep the residue a check rather than nodes built from `MultipleOf`.
    # vtjson computes it with Python's operators, so an int subclass's own
    # `__sub__`, and then `__mod__` on what that returns, decide; valgebra's
    # `MultipleOf` asks the value's `__mod__` alone, so a node decides such a
    # subclass by another computation -- `div(3)` would admit one whose
    # `__mod__` answers 0, which vtjson refuses.
    def check(obj: object) -> bool:
        if not isinstance(obj, int):
            return False
        try:
            # `(obj - remainder) % divisor`, not `obj % divisor == remainder`:
            # the two agree only where `remainder` is already the canonical
            # residue, and vtjson accepts any integer pair with a nonzero
            # divisor.
            return (obj - remainder) % divisor == 0
        except Exception:  # noqa: BLE001  (arithmetic that raises is not a residue)
            return False

    return _predicate(check, _this_construct())


@_needs_arguments
def close_to(
    x: float,
    rel_tol: float | None = None,
    abs_tol: float | None = None,
) -> CompiledValidator:
    """Require ``value`` to be close to ``x`` (``math.isclose`` semantics)."""
    _number(x, "value")
    tolerances: dict[str, float] = {}
    if rel_tol is not None:
        tolerances["rel_tol"] = _number(rel_tol, "relative tolerance")
    if abs_tol is not None:
        tolerances["abs_tol"] = _number(abs_tol, "absolute tolerance")

    def check(obj: object) -> bool:
        # `math.isclose` reads a `Decimal` or a `Fraction` happily; vtjson counts
        # neither as a number, so the type test decides before the tolerance does.
        if not isinstance(obj, int | float):
            return False
        try:
            return math.isclose(obj, x, **tolerances)
        except ValueError:
            # A tolerance `math.isclose` refuses does not make a value close.
            return False

    return _predicate(check, _this_construct())


@_wrapper_class
def filter(  # noqa: A001  (mirrors vtjson's public name)
    filter: object,  # noqa: A002  (mirrors vtjson's parameter name)
    schema: object,
    filter_name: str | None = None,
) -> CompiledValidator:
    """Validate ``schema`` against ``filter(value)`` (a transform-then-check).

    The check is named as vtjson names the filter: by ``filter_name``, else by
    the callable's own name, and a lambda or a callable with none as `filter`.
    """
    if filter_name is not None:
        _text(filter_name, "filter name")
    if not callable(filter):
        msg = "the filter is not callable"
        raise SchemaError(msg)
    name = filter_name or str(getattr(filter, "__name__", "filter"))
    if name == "<lambda>":
        name = "filter"

    def build(*, open_records: bool) -> CompiledValidator:
        inner = _translate(schema, open_records=open_records)

        def check(obj: object) -> bool:
            try:
                return inner.is_valid(filter(obj))
            except Exception:  # noqa: BLE001  (a transform error means non-member)
                return False

        return _predicate(check, name)

    return _deferred(build)


@_wrapper_class
def fields(d: Mapping[object, object]) -> CompiledValidator:
    """Require each attribute named in ``d`` to be present and match its schema.

    A name is read as vtjson reads a dict key, so a trailing `?` marks the
    attribute optional and `optional_key` says the same. vtjson reads an
    optional attribute the value lacks anyway, and the read raises out of
    `validate`; here the value is rejected, so an optional attribute decides
    like a required one.
    """
    if not isinstance(d, Mapping):
        msg = f"the attributes {d!r} are not a Mapping"
        raise SchemaError(msg)
    for name in d:
        if not isinstance(name, str | optional_key):
            msg = f"the attribute name {name!r} is not a string or an optional_key"
            raise SchemaError(msg)
    # Two spellings of one name are one attribute holding the schema written
    # last, as vtjson's mapping of them holds it.
    named = {_read_key(name)[0]: schema for name, schema in d.items()}
    construct = _this_construct()

    def build(*, open_records: bool) -> CompiledValidator:
        # Translated once, when the mode is known, and never per value: a schema
        # vtjson refuses is refused here, rather than read as a rejection.
        inner = {
            name: _translate(schema, open_records=open_records)
            for name, schema in named.items()
        }
        return _predicate(lambda obj: _attributes_match(inner, obj), construct)

    return _deferred(build)


@_wrapper_class
def protocol(schema: object, dict: bool = False) -> CompiledValidator:  # noqa: A002, FBT001, FBT002
    """Structurally check the type hints of ``schema`` (a class).

    By default the hints are checked against the value's attributes; with
    ``dict=True`` they are checked against a mapping's items. No ``isinstance``
    check is performed, mirroring vtjson — which is also how a `Protocol` and a
    `NamedTuple` written directly as a schema are read.
    """
    # The gate is asked here rather than inside the deferred build: vtjson
    # refuses this schema when it is written, and a construct that refuses its
    # arguments only once a value arrives is not a construction-time check.
    if not isinstance(dict, bool):
        msg = f"the dict flag {dict!r} is not a boolean"
        raise SchemaError(msg)
    _annotated(schema)
    return _deferred(
        lambda *, open_records: _structural(
            schema, as_dict=dict, open_records=open_records
        )
    )


@_wrapper_class
def quote(schema: object) -> CompiledValidator:
    """Match ``schema`` as a literal by equality, not as a schema to interpret."""
    return _predicate(lambda obj: obj == schema, _this_construct())


@_wrapper_class
def set_name(schema: object, name: str, reason: bool = False) -> CompiledValidator:  # noqa: FBT001, FBT002
    """Accept vtjson's ``set_name``; the name is cosmetic, so it is ignored."""
    _text(name, "name")
    if not isinstance(reason, bool):
        msg = f"the reason flag {reason!r} is not a boolean"
        raise SchemaError(msg)
    del name, reason
    return _deferred(
        lambda *, open_records: _translate(schema, open_records=open_records)
    )


@_wrapper_class
def set_label(schema: object, *labels: str, debug: bool = False) -> CompiledValidator:
    """Accept vtjson's ``set_label``; the labels are ignored.

    Labels matter only with validate-time ``subs`` substitution, which is not
    supported — use the ``recursive`` fixpoint for recursion instead.

    Strictness stops here. vtjson validates the labeled schema strictly whatever
    the ambient flag says, so an enclosing ``lax`` does not reach the record
    inside, and neither does ``validate(strict=False)``. The mode is settled
    rather than carried; the translation waits for the schema to be compiled,
    and the labels are checked now, as vtjson checks them.
    """
    for label in labels:
        _text(label, "label")
    if not isinstance(debug, bool):
        msg = f"the debug flag {debug!r} is not a boolean"
        raise SchemaError(msg)
    del labels, debug
    return _deferred(_in_own_mode(schema, open_records=False))


def _in_own_mode(
    schema: object, *, open_records: bool
) -> Callable[..., CompiledValidator]:
    """Return a build translating ``schema`` under ``open_records`` alone.

    The ambient mode a `_Deferred` hands its build is dropped: a wrapper's own
    mode is the innermost one, and vtjson's innermost wrapper decides.
    """

    def build(**_ambient: bool) -> CompiledValidator:
        return _translate(schema, open_records=open_records)

    return build


def make_type(
    schema: object,
    name: str | None = None,
    strict: bool = True,  # noqa: FBT001, FBT002
    debug: bool = False,  # noqa: FBT001, FBT002
    subs: Mapping[str, object] | None = None,
) -> type:
    """Return an ``isinstance``-able type backed by the schema's validator.

    A non-empty ``subs`` is refused rather than ignored: silently dropping a
    substitution would build a type over a schema the caller did not ask for.
    """
    del debug
    if subs:
        msg = (
            "validate-time subs substitution is not supported; "
            "express recursion with valgebra's recursive fixpoint"
        )
        raise NotImplementedError(msg)
    if name is None:
        name = str(schema.__name__) if hasattr(schema, "__name__") else "schema"

    class _Meta(type):
        # vtjson compiles the schema at every `isinstance`, so a schema it refuses
        # is refused there rather than here, and one a caller changes is read again.
        def __instancecheck__(cls, instance: object) -> bool:
            return _translated_for_a_call(schema, open_records=not strict).is_valid(
                instance
            )

    return _Meta(name, (), {})


def safe_cast(schema: object, obj: object) -> object:
    """Validate ``obj`` against ``schema`` and return it unchanged.

    It is a validator's `ensure`, which hands a member back as itself, and a
    refusal carries one failure, as `validate`'s does: `limit=1` stops the walk
    at the first.
    """
    try:
        return _translated_for_a_call(schema, open_records=False).ensure(obj, limit=1)
    except ValidationError as refusal:
        _named(refusal, "object")
        raise


@_wrapper_class
def lax(schema: object) -> CompiledValidator:
    """Admit a key no clause of its record claims, throughout the subtree.

    Laxness settles only what happens to an *unclaimed* key. A record's named
    fields and its typed catch-all are clauses either way, so both still decide
    the keys they claim.

    The mode is settled here, so an enclosing wrapper's does not reach inside,
    and the translation waits for the schema to be compiled, as vtjson's does:
    a schema vtjson refuses is refused then, not when `lax` is called.
    """
    return _deferred(_in_own_mode(schema, open_records=True))


@_wrapper_class
def strict(schema: object) -> CompiledValidator:
    """Reject a key no clause of its record claims, throughout the subtree.

    That is what a translated schema already denotes, so this is the identity on
    a spec. It is not the identity on an already-built validator: a validator
    carries the mode it was built with, and vtjson's innermost wrapper is the one
    that decides. The translation waits for the schema to be compiled, as `lax`
    says.
    """
    return _deferred(_in_own_mode(schema, open_records=False))
