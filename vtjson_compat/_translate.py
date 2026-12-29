"""The vtjson-to-valgebra translator and its shared helpers.

``_translate`` turns a vtjson-style schema spec into a valgebra validator. It is
a translator, not a passthrough: several vtjson implicit forms differ from
valgebra's native frontend (lists, ``float``), and where vtjson is lax the lax
meaning is expressed with the algebra so the accept/reject decision matches.
"""

import contextvars
import copy
import functools
import importlib
import inspect
import math
import operator
import threading
import typing
from collections import UserString
from collections.abc import (
    Callable,
    Collection,
    Container,
    Iterable,
    Mapping,
    Sequence,
)
from collections.abc import Set as AbstractSet
from itertools import filterfalse
from types import FunctionType, UnionType
from typing import (
    Any,
    Generic,
    Literal,
    NamedTuple,
    TypeVar,
    Union,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
)

from ._valgebra_api import CompiledValidator, ValidationError
from ._valgebra_api import (
    annotated as _annotated_by,
)
from ._valgebra_api import (
    anything as _anything,
)
from ._valgebra_api import (
    complement as _complement,
)
from ._valgebra_api import (
    fixed_sequence as _fixed_sequence,
)
from ._valgebra_api import (
    instance_of as _instance_of,
)
from ._valgebra_api import (
    intersect as _intersect,
)
from ._valgebra_api import (
    markers as _markers,
)
from ._valgebra_api import (
    recursive as _recursive,
)
from ._valgebra_api import (
    refined as _refined,
)
from ._valgebra_api import (
    union as _union,
)
from ._valgebra_api import (
    validator as _validator,
)

# The builtin `dict`, captured before `protocol`'s `dict=` parameter shadows it.
_DICT = dict


class SchemaError(Exception):
    """A schema's own arguments are malformed, so it denotes no set of values.

    Distinct from ``ValidationError``, which reports a value outside a
    well-formed schema. The separation is what lets a caller tell a bad document
    from a bad schema: a bound that cannot be compared against, or a pattern that
    cannot be compiled, would otherwise become a validator with a constant
    verdict and no explanation.
    """


def _bound(value: object, role: str) -> object:
    """Return a comparison bound, refusing one nothing can be ordered against.

    vtjson refuses such a bound when the schema is built. Handed to valgebra, it
    is decided by valgebra's rules instead: a refinement admitting no value, or
    a `NotImplementedError` for `None`. Self-comparison is the probe: it needs
    no second operand and no assumption about what will be validated.
    """
    try:
        # Whether the operator exists at all is the question being asked, so
        # the checker cannot be expected to know that it does.
        _ = value <= value  # noqa: PLR0124  # ty: ignore[unsupported-operator]
    except Exception as exc:
        msg = f"the {role} bound {value!r} does not support comparison"
        raise SchemaError(msg) from exc
    return value


def _integer(value: object, role: str) -> int:
    """Return ``value`` as an integer, or refuse the schema."""
    if not isinstance(value, int):
        msg = f"the {role} {value!r} is not an integer"
        raise SchemaError(msg)
    return value


def _text(value: object, role: str) -> str:
    """Return ``value`` as a string, or refuse the schema."""
    if not isinstance(value, str):
        msg = f"the {role} {value!r} is not a string"
        raise SchemaError(msg)
    return value


def _number(value: object, role: str) -> int | float:
    """Return ``value`` as a real number, or refuse the schema."""
    if not isinstance(value, (int, float)):
        msg = f"the {role} {value!r} is not a number"
        raise SchemaError(msg)
    return value


class compiled_schema:  # noqa: N801  (vtjson's name)
    """The base of a schema that decides by itself, as vtjson's is.

    Its `__validate__` answers the empty string for a member and an explanation
    for anything else. Over the algebra that is an opaque predicate, and nothing
    the base adds is a set: `_hooked` reads a subclass as it reads any object
    carrying the hook. What the base adds is the class written bare, which vtjson
    instantiates, and a name for what `compile` gives.
    """

    __slots__ = ()

    __name__: str

    def __validate__(
        self,
        obj: object,
        name: str,
        strict: bool,  # noqa: FBT001
        subs: Mapping[str, object],
    ) -> str:
        """Admit every value, as vtjson's does until a subclass says otherwise."""
        del obj, name, strict, subs
        return ""

    def is_valid(self, obj: object) -> bool:
        """Whether ``obj`` is a member, which anything `compile` gives can answer."""
        return _hooked(self, open_records=False).is_valid(obj)


class wrapper:  # noqa: N801  (vtjson's name)
    """The base of a schema written in terms of other schemas, as vtjson's is.

    It denotes what its `__compile__` gives and no set of its own, as a reference
    denotes its definition, so the translator reads through it and leaves nothing
    of it in the validator.
    """

    __slots__ = ()

    def __compile__(self, _deferred_compiles: object = None) -> object:
        """Admit every value, as vtjson's does until a subclass says otherwise."""
        del _deferred_compiles
        return _compile(_anything)


class _Waiting:
    """A schema that takes the mode it is read under when it is translated."""

    # `is_valid` is the one attribute served without `__getattr__`, since a schema
    # compiled once is asked it on the hot path.
    __slots__ = ("_settled", "is_valid")

    _settled: CompiledValidator | None

    def _under(self, *, open_records: bool) -> CompiledValidator:
        """Return the validator this schema denotes under ``open_records``."""
        raise NotImplementedError

    def __getattr__(self, name: str) -> object:
        # A dunder asks what the object is, which building cannot answer: a schema
        # that does not build is still a schema with no `__validate__`.
        if name.startswith("__"):
            raise AttributeError(name)
        if self._settled is None:
            self._settled = self._under(open_records=False)
        return getattr(self._settled, name)

    def __repr__(self) -> str:
        return repr(self._under(open_records=False))


class _Deferred(_Waiting, wrapper):
    """A construct holding what it needs to translate, but not the mode.

    vtjson threads strictness as a call-time flag, so a combinator sitting
    between a wrapper and a record does not stop it: `lax(union({"a": int},
    str))` reaches the record. A construct that translated its arguments when it
    was called would have settled a mode already, and the enclosing wrapper
    would have nothing left to reach.

    `lax`, `strict` and `set_label` are deferred as well, and each settles the
    mode by building with its own whatever it is handed, so the innermost
    wrapper decides and the translation still waits, as vtjson's compile does.

    Every validator attribute is served from a strict build, so a construct used
    on its own is a validator like any other.
    """

    __slots__ = ("_build",)

    def __init__(self, build: Callable[..., CompiledValidator]) -> None:
        self._build = build
        self._settled = None

    def _under(self, *, open_records: bool) -> CompiledValidator:
        return self._build(open_records=open_records)

    def __compile__(self, _deferred_compiles: object = None) -> object:
        return _compile(self, _deferred_compiles)


class _Compiled(_Waiting, compiled_schema):
    """A schema compiled once, taking `strict` when it validates, as vtjson's does.

    vtjson reads the schema when it compiles it and takes the mode later. Here a
    mode is built when it is first asked for, so the containers the first build
    reads are copied, and a later one reads the copies: a schema its caller
    changes after `compile` is, in both modes, the schema that was compiled.

    One made during a translation may hold the back edge of a fixpoint still
    being closed, so its build serves that translation and is not kept.

    ``_narrowed_by`` holds the markers of a bound, which `_meet` writes on the
    class the bound stands beside, and nothing for any other schema. ``_matches``
    holds what a `regex` or a `glob` asks of a string, which a mapping keyed by one
    asks of its keys.
    """

    __slots__ = ("_builds", "_held", "_matches", "_narrowed_by", "_schema")

    def __init__(self, schema: object) -> None:
        self._schema = schema
        self._builds: dict[bool, CompiledValidator] = {}
        self._held: dict[int, tuple[object, object]] | None = None
        self._matches: Callable[[str], object] | None = None
        self._narrowed_by: tuple[object, ...] = ()
        self._settled = None

    def _under(self, *, open_records: bool) -> CompiledValidator:
        built = self._builds.get(open_records)
        if built is not None:
            return built
        if self._held is None and _RECURSION.state.depth:
            return _translate(self._schema, open_records=open_records)
        built, read = _read_through(
            self._schema, open_records=open_records, held=self._held
        )
        if self._held is None and read is not None:
            self._held = {key: (part, _copied(part)) for key, part in read.items()}
        self._builds[open_records] = built
        return built

    def __validate__(
        self,
        obj: object,
        name: str = "object",
        strict: bool = True,  # noqa: FBT001, FBT002
        subs: Mapping[str, object] | None = None,
    ) -> str:
        """Answer as vtjson's does: empty for a member, an explanation otherwise."""
        if subs:
            msg = (
                "validate-time subs substitution is not supported; "
                "express recursion with valgebra's recursive fixpoint"
            )
            raise NotImplementedError(msg)
        try:
            self._under(open_records=not strict).validate(obj, limit=1)
        except ValidationError as exc:
            return str(_named(exc, name))
        return ""


def _compile(schema: object, _deferred_compiles: object = None) -> compiled_schema:
    """Compile ``schema``, under the name vtjson documents for a `__compile__`.

    vtjson's table of deferred compiles is opaque by its own documentation, and
    this thread's `_Recursion` holds what it holds, so it is taken and not read.
    Outside a translation the schema is built now, since vtjson refuses a schema
    when it compiles one. Inside one, the translation that asked refuses it. A
    caller's `wrapper` gives what its `__compile__` gives, read in the order
    vtjson reads them, where one of the layer's own waits for its mode.
    """
    del _deferred_compiles
    if isinstance(schema, compiled_schema):
        return schema
    if isinstance(schema, type) and issubclass(schema, compiled_schema):
        return _instantiated(schema)
    if (
        isinstance(schema, wrapper)
        and not isinstance(schema, _Deferred)
        and not hasattr(schema, "__validate__")
    ):
        return _compile(schema.__compile__(_deferred_compiles=None))
    if type(schema) is CompiledValidator:
        return _built(schema)
    made = _Compiled(schema)
    if not _RECURSION.state.depth:
        made.is_valid = made._under(open_records=False).is_valid  # noqa: SLF001
    return made


def _deferred(build: Callable[..., CompiledValidator]) -> CompiledValidator:
    """Return a construct that waits for a strictness mode before translating.

    Typed as the validator it stands in for: `_Deferred` serves every validator
    attribute from a strict build, and no static type says so.
    """
    return _Deferred(build)  # ty: ignore[invalid-explicit-return]


def _matching(
    match: Callable[[str], object], validator: CompiledValidator
) -> CompiledValidator:
    """Hold beside ``validator`` the ``match`` that decides a string under it.

    Typed as the validator it stands in for, as `_deferred` is.
    """
    made = _built(validator)
    made._matches = match  # noqa: SLF001
    return made  # ty: ignore[invalid-explicit-return]


def _built(
    validator: CompiledValidator, narrowed_by: tuple[object, ...] = ()
) -> _Compiled:
    """Compile a validator already built, which is itself in each mode."""
    made = _Compiled(validator)
    made._builds = {False: validator, True: validator}  # noqa: SLF001
    made._narrowed_by = narrowed_by  # noqa: SLF001
    made.is_valid = validator.is_valid
    return made


def _narrowing(bounds: Mapping[str, object]) -> CompiledValidator:
    """Build the values every one of ``bounds`` admits, holding their markers.

    Typed as the validator it stands in for, as `_deferred` is.
    """
    narrowed_by = _markers(bounds)
    return _built(_refined(narrowed_by), narrowed_by)  # ty: ignore[invalid-explicit-return]


def _attributes(inner: Mapping[Any, CompiledValidator], name: str) -> CompiledValidator:
    """Build the objects carrying every attribute in ``inner``, each satisfying it.

    What each attribute is asked is read once, here, and never per value.
    """
    asked = [(attribute, validator.is_valid) for attribute, validator in inner.items()]

    def check(obj: object) -> bool:
        try:
            for attribute, admits in asked:
                if not admits(getattr(obj, attribute)):
                    return False
        except Exception:  # noqa: BLE001  (an attribute that cannot be read is absent)
            return False
        return True

    return _predicate(check, name)


def _annotated(schema: object) -> None:
    """Refuse a schema no type hints can be read from.

    vtjson asks only whether the class carries ``__annotations__`` at all, and
    asks it when the schema is built. A class carrying an empty one is a
    prototype that constrains nothing, not a malformed schema.
    """
    if not hasattr(schema, "__annotations__"):
        msg = f"the schema {schema!r} does not have type annotations"
        raise SchemaError(msg)


def _structural(
    schema: object, *, as_dict: bool, open_records: bool = False
) -> CompiledValidator:
    """Check ``schema``'s type hints against a value, with no instance check.

    The value's own class is not consulted, so two classes declaring the same
    hints are the same schema and a wider class satisfies a narrower one. With
    ``as_dict`` the hints are matched against a mapping's items, as the dict
    schema vtjson builds from them, otherwise against the value's attributes.

    A class declaring no hints constrains nothing, so the schema it makes admits
    every value. Refusing that is a divergence: vtjson refuses only a schema it
    cannot read hints *from*, which is one carrying no annotations at all.
    """
    _annotated(schema)
    declared = _declared_fields(schema)
    if as_dict:
        # A `TypedDict` denotes an open set, and valgebra reads it that way;
        # vtjson reads the declaration as a record refusing a key it does not
        # declare, so the record is built from the declaration, and
        # `open_records` frees every key as it does for every other record.
        record: dict[object, object] = {
            optional_key(name, _optional=optional): hint
            for name, optional, hint in declared
        }
        return _translate_dict(record, open_records=open_records)
    # An attribute schema declares no key, so laxness has nothing to free here.
    # vtjson reads an optional attribute the value lacks anyway, and the read
    # raises out of `validate`; the value is rejected here, so an optional
    # attribute decides as a required one does.
    inner = {
        name: _translate(hint, open_records=open_records) for name, _, hint in declared
    }
    return _attributes(inner, _name(schema))


# vtjson reads the presence qualifiers from `typing` alone; one
# `typing_extensions` defines for itself is a hint like any other.
_REQUIRED = typing.Required
_NOT_REQUIRED = typing.NotRequired


def _declared_fields(schema: object) -> list[tuple[str, bool, object]]:
    """Return the fields ``schema``'s hints declare, as vtjson's `_to_dict` reads them.

    Each is its name as written, whether it is optional, and the schema its
    hint gives. The hints are read
    with their qualifiers and their `Annotated` metadata kept, and presence by
    the class's own `__total__` and a `Required` or `NotRequired` at the top of
    a hint, which is stripped: a field of a total class is required unless it
    says `NotRequired`, and one of a class that is not total is optional unless
    it says `Required`. `__required_keys__` is not asked, so a field a total
    base declares is optional in a subclass declared `total=False`, and a
    qualifier written as a string under `from __future__ import annotations`,
    which the class's own key sets cannot see, still counts. A schema that is
    not a class has no hints vtjson reads.
    """
    if not isinstance(schema, type):
        msg = f"the schema {schema!r} does not have type hints"
        raise SchemaError(msg)
    total = getattr(schema, "__total__", True)
    if not isinstance(total, bool):
        total = True
    declared: list[tuple[str, bool, object]] = []
    for name, hint in get_type_hints(schema, include_extras=True).items():
        origin = get_origin(hint)
        qualified = origin in (_REQUIRED, _NOT_REQUIRED)
        if total:
            optional = qualified and origin is _NOT_REQUIRED
        else:
            optional = not (qualified and origin is _REQUIRED)
        declared.append((name, optional, get_args(hint)[0] if qualified else hint))
    return declared


def _predicate(
    check: FunctionType | functools.partial[Any], name: str, *, kind: object = object
) -> CompiledValidator:
    """Build a validator that admits a ``kind`` iff ``check(value)`` is truthy.

    valgebra names a failed predicate by its callable's `__qualname__`, so the
    check takes ``name``, the name vtjson's message gives the schema, where the
    layer's own, ``email.<locals>.check``, would stand. Each check is made for
    its one schema, so the name renames nothing else.

    valgebra asks the kind first, so a value of another calls no Python.
    """
    check.__qualname__ = name  # ty: ignore[invalid-assignment]
    return _annotated_by(kind, check)


def _to_name(item: object) -> str:
    """Return the name vtjson gives ``item`` inside the name of a construct."""
    if hasattr(item, "__name__"):
        return str(item.__name__)
    if isinstance(item, str):
        return repr(item)
    if item is Ellipsis:
        return "..."
    return str(item)


def _generic_name(origin: object, arguments: Sequence[object]) -> str:
    """Return the name vtjson gives a generic: its origin, then its arguments."""
    return f"{_to_name(origin)}[{','.join(_to_name(item) for item in arguments)}]"


# The call a factory is building a construct for: set by the decorator that sees
# it, and read in the factory's body for the name the checks it makes take. Most
# constructs make no check, so a name is written where one is asked for.
_BUILDING: contextvars.ContextVar[
    tuple["_CallName", tuple[object, ...], dict[str, object]]
] = contextvars.ContextVar("_BUILDING")


def _this_construct() -> str:
    """Return the name vtjson gives the construct being built."""
    named, args, kwargs = _BUILDING.get()
    return named(args, kwargs)


_POSITIONAL = (
    inspect.Parameter.POSITIONAL_ONLY,
    inspect.Parameter.POSITIONAL_OR_KEYWORD,
)


class _CallName:
    """The name vtjson gives a construct, read off the call that made it.

    vtjson names a construct by the call that made it: its class, then each
    argument as it was passed, a positional one bare unless the parameter has a
    default, and one equal to its default left out, so `div(3)` and
    `div(divisor=3)` are two names for one schema. A construct given a `name`
    takes that one. The signature is read once, when the factory is tagged, so
    a call pays for its own arguments alone; a call the signature refuses raises
    when it is made, and a comparison with a default that raises leaves the
    construct's bare name.
    """

    def __init__(self, construct: str, signature: inspect.Signature) -> None:
        parameters = signature.parameters.values()
        self.construct = construct
        self.defaults = {
            p.name: p.default for p in parameters if p.default is not p.empty
        }
        self.variadic = any(p.kind is p.VAR_POSITIONAL for p in parameters)
        self.positional = [p.name for p in parameters if p.kind in _POSITIONAL]
        self.named = (
            self.positional.index("name") if "name" in self.positional else None
        )

    def __call__(self, args: tuple[object, ...], kwargs: dict[str, object]) -> str:
        """Return the name of the construct ``args`` and ``kwargs`` make."""
        if not args and not kwargs:
            return self.construct
        try:
            if self.named is not None:
                given = kwargs.get(
                    "name", args[self.named] if len(args) > self.named else None
                )
                if given is not None:
                    return str(given)
            parts: list[str] = []
            for index, arg in enumerate(args):
                key = "" if self.variadic else self.positional[index]
                if self.variadic or key not in self.defaults:
                    parts.append(_to_name(arg))
                elif arg != self.defaults[key]:
                    parts.append(f"{key}={_to_name(arg)}")
            parts.extend(
                f"{key}={_to_name(value)}"
                for key, value in kwargs.items()
                if key not in self.defaults or value != self.defaults[key]
            )
        except Exception:  # noqa: BLE001  (a name is no reason to refuse a schema)
            return self.construct
        return f"{self.construct}({','.join(parts)})" if parts else self.construct


def _takes_one(schema: Callable[..., object]) -> bool:
    """Whether ``schema`` is a plain function one positional argument fills.

    Its code object answers for a fraction of the signature `inspect` builds. A
    function with an attribute of its own may carry the signature of another, and
    anything this does not recognize is `inspect`'s to answer.
    """
    if type(schema) is not FunctionType or schema.__dict__:
        return False
    code = schema.__code__
    required = code.co_argcount - len(schema.__defaults__ or ())
    fills = code.co_argcount > 0 or bool(code.co_flags & inspect.CO_VARARGS)
    return fills and required <= 1 and not code.co_kwonlyargcount


def _called(schema: Callable[..., object]) -> CompiledValidator:
    """Admit a value ``schema`` returns a truthy answer for, as vtjson does.

    vtjson binds one argument to the callable's signature when it compiles the
    schema, and refuses the schema where that fails: a callable needing two
    arguments, or none, or one only by keyword. The question is vtjson's own,
    so a signature `inspect` cannot read raises what it raises there.

    vtjson reads a call that raises as a failure, the same answer as a falsy
    one. Let out, the raise would stop valgebra's walk, and a stop is no
    answer: `complement` would refuse the value its schema refuses, where
    vtjson's admits it. The truth of the answer is read inside the same guard,
    since vtjson reads it there.
    """
    if not _takes_one(schema):
        try:
            inspect.signature(schema).bind("test_value")
        except TypeError:
            msg = f"{_name(schema)!r} cannot be called with a single argument"
            raise SchemaError(msg) from None

    # valgebra calls a callable in metadata, except a typing form, which it
    # reads as metadata it does not recognize and ignores. vtjson calls every
    # callable schema, `Iterable[int]` and a generic alias included, so the
    # call is made through a function of this module, which valgebra calls.
    def called(obj: object) -> bool:
        try:
            return bool(schema(obj))
        except Exception:  # noqa: BLE001  (vtjson reads a raise as a failure)
            return False

    return _predicate(called, _name(schema))


def _name(schema: object) -> str:
    """Return the name vtjson gives ``schema`` in a message."""
    return str(getattr(schema, "__name__", schema))


def _hooked(schema: object, *, open_records: bool) -> CompiledValidator:
    """Validate by the ``__validate__`` hook ``schema`` carries, as vtjson does.

    vtjson calls the hook with the strictness in force and reads the empty
    string as a pass, any other answer as a failure. The hook is code deciding
    as it likes, so the predicate is the whole of the meaning rather than one
    part of it. It is read once, when the schema is built, as vtjson reads it.
    """
    hook = schema.__validate__  # ty: ignore[missing-attribute]
    strict = not open_records

    def check(obj: object) -> bool:
        # vtjson passes the path to the value as `name`, and positionally under
        # a sequence; a predicate is told neither, so the hook is called by
        # keyword with the name vtjson gives a value validated alone.
        return hook(obj, name="object", strict=strict, subs={}) == ""

    return _predicate(check, _name(schema))


def _constant(schema: object) -> CompiledValidator:
    """Admit the values equal to ``schema``, which is vtjson's reading of a constant.

    valgebra reads a constant as a literal of itself, but refuses the objects the
    typing runtime builds to name a type rather than be one: a type variable, a
    `ParamSpec` and its `args` and `kwargs`, a `TypeVarTuple`, a forward
    reference. vtjson has no rule for any of them, so each is a constant there,
    and a refusal let out here would raise where vtjson decides.

    A marker of `annotated_types` and a compiled pattern narrow a schema in
    `Annotated`, so valgebra refuses one written in a schema's place, where vtjson
    reads a constant. `Literal` is how valgebra takes one as the object it is.
    """
    try:
        return _validator(schema)
    except NotImplementedError:
        pass
    try:
        return _validator(Literal[schema])  # ty: ignore[invalid-type-form]
    except Exception:  # noqa: BLE001  (a marker that will not hash is compared too)
        return _equal_to(schema)


def _equal_to(schema: object) -> CompiledValidator:
    """Admit a value unless it answers ``!=`` against ``schema``, as vtjson asks.

    The question is vtjson's `!=` rather than `==`, since a value may answer the
    two apart, and the predicate is the whole of the dynamic part: one object,
    compared once.
    """
    return _predicate(lambda obj: not obj != schema, _to_name(schema))  # noqa: SIM202  (vtjson asks `!=`)


_Factory = TypeVar("_Factory", bound=Callable[..., CompiledValidator])


def _as_compiled(func: _Factory) -> _Factory:
    """Give back a `compiled_schema`, as the class vtjson writes this construct as.

    The construct is named as vtjson names it, by the call, while it is built.
    """
    named = _CallName(getattr(func, "__name__", ""), inspect.signature(func))

    @functools.wraps(func)
    def made(*args: object, **kwargs: object) -> object:
        token = _BUILDING.set((named, args, kwargs))
        try:
            return _compile(func(*args, **kwargs))
        finally:
            _BUILDING.reset(token)

    return made  # ty: ignore[invalid-explicit-return]


def _nullary(func: _Factory) -> _Factory:
    """Tag a construct factory vtjson also accepts bare, without a call.

    vtjson auto-instantiates a bare construct *class* used as a schema (e.g.
    ``{ip_address: int}`` keys by IP without writing ``ip_address()``). The
    compatibility constructs are factory functions, so a bare one would otherwise
    fall into the predicate branch and be called *on the value*; this tag tells
    ``_translate`` to instantiate it instead, matching vtjson.
    """
    made = _as_compiled(func)
    made.__dict__["_vtjson_nullary"] = True
    return made


def _needs_arguments(func: _Factory) -> _Factory:
    """Tag a construct whose class vtjson cannot instantiate without arguments.

    vtjson instantiates a bare construct class when it compiles one, and refuses
    the schema where that fails. Called on the value instead, the factory would
    answer a validator, whose truth admits everything.
    """
    made = _as_compiled(func)
    made.__dict__["_vtjson_bare"] = _refused_bare
    return made


def _wrapper_class(func: _Factory) -> _Factory:
    """Tag a construct whose class vtjson reads bare as an instance check.

    vtjson instantiates only what derives from `compiled_schema`, and `union`
    and its like derive from `wrapper`, so a bare one is a class like any other.
    No value here is an instance of a construct the layer writes as a function,
    so it admits nothing. What the factory gives is a `wrapper`, and one that
    settled its validator already waits for a mode it does not read. The
    construct is named as vtjson names it, by the call, while it is built.
    """
    named = _CallName(getattr(func, "__name__", ""), inspect.signature(func))

    @functools.wraps(func)
    def made(*args: object, **kwargs: object) -> object:
        token = _BUILDING.set((named, args, kwargs))
        try:
            built = func(*args, **kwargs)
        finally:
            _BUILDING.reset(token)
        if isinstance(built, _Deferred):
            return built
        return _Deferred(lambda *, open_records: built)  # noqa: ARG005

    made.__dict__["_vtjson_bare"] = _admitting_nothing
    return made  # ty: ignore[invalid-explicit-return]


def _refused_bare(schema: Callable[..., object]) -> CompiledValidator:
    msg = f"{_name(schema)!r} does not have a no-argument constructor"
    raise SchemaError(msg)


def _admitting_nothing(_schema: Callable[..., object]) -> CompiledValidator:
    return _complement(_anything)


def _require(module: str, extra: str) -> object:
    """Import an optional dependency, naming the extra that installs it.

    The extra is the caller's to state: the constructs are split across more
    than one, so a single hard-coded name sends half of them somewhere that
    does not provide what they need.
    """
    try:
        return importlib.import_module(module)
    except ImportError as exc:
        msg = (
            f"the '{module}' package is required for this vtjson construct; "
            f"install it with: pip install valgebra-vtjson[{extra}]"
        )
        raise ImportError(msg) from exc


# Scalar types mapped to their valgebra validators, each built once, since a
# validator never changes. `float` follows vtjson and also admits ints; `float_`
# is the floats-only set (valgebra's own `float`).
_SCALAR: dict[object, CompiledValidator] = {
    bool: _validator(bool),
    int: _validator(int),
    str: _validator(str),
    bytes: _validator(bytes),
    float: _union(int, float),
    type(None): _validator(None),
}

# The classes whose values valgebra reads as vtjson reads a constant, where the
# value is of the class itself: none carries a hook, a name or metadata, so none of
# the questions `_translate` asks first can answer.
_CONSTANTS = frozenset({str, int, bool, bytes, type(None)})

# The classes valgebra reads as vtjson does, where `float` admits an int here.
_CLASSES = frozenset({str, int, bool, bytes})


def _near(value: float) -> CompiledValidator:
    """Build the set a bare float constant denotes: the floats close to ``value``.

    vtjson reads a float schema as a tolerance rather than an identity, so
    ``1.5`` admits any float within ``math.isclose``'s default relative
    tolerance of it. The type test is what keeps the layer's documented reading
    of a constant as a *typed* singleton: an ``int`` equal to the bound is a
    separate, ledgered divergence and is not widened here.
    """

    def check(obj: object) -> bool:
        return type(obj) is float and math.isclose(obj, value)

    return _predicate(check, f"close_to({_to_name(value)})")


class _CycleError(Exception):
    """Signal that a container leads back to one already being translated."""

    def __init__(self, target: int) -> None:
        super().__init__(target)
        self.target = target


class _Recursion:
    """One thread's translation in progress.

    ``path`` holds the containers currently being descended into, so re-entering
    one is a cycle. ``targets`` holds the ones found to be cyclic, and ``edges``
    the placeholder standing for each while its body is built. ``depth`` says
    whether a translation is already under way, which is what makes the retry
    happen at the top rather than wherever the cycle was noticed.

    ``read`` holds each container the translation read, by identity, which is
    what a caller may change in place, wherever the schema holds it, and ``asked``
    counts the answers a caller's own `wrapper` gave. ``built`` holds what each
    construct was translated to, beside the construct, whose identity it keeps from
    reuse. ``read`` is `None` outside `_read_through`, where nothing is recorded,
    so a construct asked by itself leaves no schema in the thread. ``held`` gives
    the copies a compiled schema's later mode reads in place of the containers.
    """

    __slots__ = ("asked", "built", "depth", "edges", "held", "path", "read", "targets")

    def __init__(
        self,
        read: dict[int, object] | None = None,
        held: Mapping[int, tuple[object, object]] | None = None,
    ) -> None:
        self.depth = 0
        self.path: set[int] = set()
        self.targets: frozenset[int] = frozenset()
        self.edges: dict[tuple[int, bool], CompiledValidator] = {}
        self.read = read
        self.asked = 0
        self.built: dict[tuple[int, bool], tuple[object, CompiledValidator]] = {}
        self.held = held


class _Thread(threading.local):
    """Each thread's translation in progress, made when the thread first asks."""

    def __init__(self) -> None:
        self.state = _Recursion()


_RECURSION = _Thread()


def _read_through(
    schema: object,
    *,
    open_records: bool,
    held: Mapping[int, tuple[object, object]] | None = None,
) -> tuple[CompiledValidator, dict[int, object] | None]:
    """Translate ``schema`` apart from any translation under way.

    Return the validator and each container the translation read, by identity, or
    `None` where a caller's own `wrapper` answered for part of it.
    """
    outer = _RECURSION.state
    read: dict[int, object] = {}
    state = _RECURSION.state = _Recursion(read, held)
    try:
        built = _translate(schema, open_records=open_records)
        return built, None if state.asked else read
    finally:
        _RECURSION.state = outer


def _copied(part: object) -> object:
    """Return a copy of a container, or the container where its class makes none."""
    if type(part) is dict or type(part) is list:
        return part.copy()
    try:
        return copy.copy(part)
    except Exception:  # noqa: BLE001  (no copy is no reason to refuse a schema)
        return part


def _translate_container(
    schema: object,
    container: Callable[..., CompiledValidator],
    *,
    open_records: bool,
) -> CompiledValidator:
    """Translate a container, as a fixpoint when it contains itself.

    A cycle costs a retry rather than a scan: the descent runs as if the schema
    were finite, and re-entering a container raises, naming it. The outermost
    call records it and starts again, so a schema that does not contain itself
    pays only for the set of containers on the current path.
    """
    state = _RECURSION.state
    if state.held is not None:
        schema = state.held.get(id(schema), (schema, schema))[1]
    if state.read is not None:
        state.read[id(schema)] = schema
    if state.depth:
        return _descend(state, schema, container, open_records=open_records)
    try:
        while True:
            try:
                return _descend(state, schema, container, open_records=open_records)
            # The retry is the mechanism, not a loop with a cost: an acyclic
            # schema never raises, and a cyclic one raises once per cycle.
            except _CycleError as cycle:
                if cycle.target in state.targets:
                    raise  # already a fixpoint, so this is not one it can close
                state.targets |= {cycle.target}
                state.path.clear()
                state.edges.clear()
    finally:
        if state.targets:
            state.targets = frozenset()
            state.edges.clear()
        state.path.clear()


def _descend(
    state: _Recursion,
    schema: object,
    container: Callable[..., CompiledValidator],
    *,
    open_records: bool,
) -> CompiledValidator:
    """Translate one container, standing in a back edge for a known cycle."""
    key = id(schema)
    if key in state.targets:
        return _fixpoint(state, schema, container, open_records=open_records)
    if key in state.path:
        raise _CycleError(key)
    state.path.add(key)
    state.depth += 1
    try:
        return container(schema, open_records=open_records)
    finally:
        state.depth -= 1
        state.path.discard(key)


def _fixpoint(
    state: _Recursion,
    schema: object,
    container: Callable[..., CompiledValidator],
    *,
    open_records: bool,
) -> CompiledValidator:
    """Translate a container known to hold itself, or give the edge standing for it.

    The set a cyclic schema denotes is the least fixpoint, so a shape reachable
    only through infinite nesting has no finite member and admits nothing.
    """
    key = id(schema)
    edge = (key, open_records)
    standing = state.edges.get(edge)
    if standing is not None:
        return standing

    def body(placeholder: CompiledValidator) -> CompiledValidator:
        state.edges[edge] = placeholder
        state.path.add(key)
        # The body counts as a descent. Without this the translations inside
        # it would each look outermost and reset the state this one holds.
        state.depth += 1
        try:
            return container(schema, open_records=open_records)
        finally:
            state.depth -= 1
            state.path.discard(key)
            del state.edges[edge]

    return _recursive(body)


def _container_translator(
    schema: object,
) -> Callable[..., CompiledValidator] | None:
    """Return the translator for ``schema``'s container kind, or `None`.

    The builtin literals first, then a container written in any other class —
    the order vtjson dispatches in, where the builtins carry no demand beyond
    their kind and any other class narrows the contract to itself.
    """
    if isinstance(schema, dict):
        return _translate_dict
    if isinstance(schema, list):
        return _translate_list
    if isinstance(schema, tuple):
        return _translate_tuple
    if isinstance(schema, AbstractSet):
        return _translate_set
    kind = _foreign_kind(schema)
    if kind is None:
        return None
    return lambda spec, *, open_records: _foreign_container(
        spec, kind, open_records=open_records
    )


def _deciding_itself(schema: object, *, open_records: bool) -> CompiledValidator | None:
    """Return the validator ``schema`` decides by, or `None` if it is a spec.

    A built validator carries the mode it was built with, which is what makes
    the innermost `lax` or `strict` the one that decides. A construct carries
    everything *but* the mode, so this is where it is given one. An object
    carrying vtjson's `__validate__` hook decides by it, and vtjson asks for the
    hook before any other reading, so a class that carries one -- a dataclass, a
    `NamedTuple` -- is read by it alone.
    """
    if isinstance(schema, _Waiting):
        return schema._under(open_records=open_records)  # noqa: SLF001
    if isinstance(schema, CompiledValidator):
        return schema
    if isinstance(schema, type) and issubclass(schema, compiled_schema):
        return _hooked(_instantiated(schema), open_records=open_records)
    if hasattr(schema, "__validate__"):
        return _hooked(schema, open_records=open_records)
    if isinstance(schema, wrapper):
        _RECURSION.state.asked += 1
        made = schema.__compile__(_deferred_compiles=None)
        return _translate(made, open_records=open_records)
    return None


def _instantiated(schema: type[compiled_schema]) -> compiled_schema:
    """Instantiate a bare subclass of `compiled_schema`, as vtjson does."""
    try:
        return schema()
    except Exception:  # noqa: BLE001  (vtjson refuses on any raise)
        msg = f"{schema.__name__!r} does not have a no-argument constructor"
        raise SchemaError(msg) from None


def _named(refusal: ValidationError, name: object) -> ValidationError:
    """Open ``refusal``'s message with ``name`` and its path as vtjson spells them.

    vtjson names the place a value failed as the name it was given and each key
    and index after it, `request['worker_info']['worker_arch']`; valgebra writes
    `at worker_info.worker_arch:`. The message reads vtjson's place and
    valgebra's expectation, and the failure's `code`, `path`, `expected` and
    `value` stay as valgebra reports them. The refusal holds one failure, so its
    message and the item's are one, and the item is read for each part of it:
    valgebra works out an attribute of the refusal when it is first asked.

    A path ends at a refused key as it does at the value under it, so the place
    takes valgebra's mark, `, key`. An undeclared key takes none, since the
    expectation names it.
    """
    failure = refusal.errors[0]
    place = "".join([f"[{segment!r}]" for segment in failure["path"]])
    if "part" in failure and failure["code"] != "extra_forbidden":
        place += ", key"
    told = (
        f"{name}{place}: expected {failure['expected']}, "
        f"got {failure['value']} [{failure['code']}]"
    )
    refusal.args = (told,)
    refusal.message = failure["message"] = told
    return refusal


#: How many schemas `validate` and `safe_cast` keep translated, the latest asked.
#: A caller writing a fresh literal each call keeps none of its own, and the
#: bound keeps those from growing the table.
_KEPT = 64

#: What a translation read: the names of each mapping named by strings alone,
#: beside the mapping, and the items of every other view a caller may change,
#: beside the view. Each is held with its items, so no identity is ever reused.
_Held = tuple[
    list[tuple[Mapping[object, object], list[object]]],
    list[tuple[Collection[object], list[object]]],
]

#: Each schema `validate` and `safe_cast` translated, by its identity and its
#: mode: the schema, held so its identity stays its own, what each container the
#: translation read held, and the translation.
_TRANSLATED: dict[tuple[int, bool], tuple[object, _Held, CompiledValidator]] = {}
_TRANSLATED_LOCK = threading.Lock()


def _contents(read: Iterable[object]) -> _Held:
    """Return what each container in ``read`` holds now, beside its live view.

    A tuple and a frozen set hold what they held, and so does the name a
    `NewType` or an alias gives a schema, which is read as a container is.

    Each kind is asked after the builtins of it, since an ABC answers in Python.
    """
    names: list[tuple[Mapping[object, object], list[object]]] = []
    items: list[tuple[Collection[object], list[object]]] = []
    for part in read:
        if isinstance(part, (dict, Mapping)):
            keys = list(part)
            if set(map(type, keys)) <= {str}:
                names.append((part, keys))
            else:
                items.append((part, keys))
            values = part.values()
            items.append((values, list(values)))
        elif not isinstance(part, (tuple, frozenset)) and isinstance(
            part, (list, set, AbstractSet, Sequence)
        ):
            items.append((part, list(part)))
    return names, items


def _unchanged(held: _Held) -> bool:
    """Whether every container a translation read holds the very items it held.

    Items are compared by identity, since two equal ones may be two schemas, `1`
    and `True` among them. Names are strings, equal only where they spell one key.
    """
    names, items = held
    for part, keys in names:
        if list(part) != keys:
            return False
    for view, parts in items:
        if len(view) != len(parts) or not all(map(operator.is_, view, parts)):
            return False
    return True


def _translated_for_a_call(schema: object, *, open_records: bool) -> CompiledValidator:
    """Return the translation `validate` and `safe_cast` check a value against.

    vtjson compiles the schema on every call, and so did this layer: a call on
    fishtest's run schema spent nearly all its time translating. A translation is
    kept for the schema it was made from, and served while every container it read
    holds what it held, so a schema changed between two calls is translated again,
    as vtjson reads it again. The translation itself says which containers it
    read, so one in an annotation's metadata or behind a class's hint is watched
    as one in plain sight is.

    A compiled schema is asked for its own build, which no change reaches. A
    schema holding a caller's own `wrapper` is not kept, since vtjson asks its
    `__compile__` on every call, and neither is a translation asked inside
    another, which may hold a fixpoint still being closed.
    """
    if type(schema) is _Compiled:
        return schema._under(open_records=open_records)  # noqa: SLF001
    key = (id(schema), open_records)
    kept = _TRANSLATED.get(key)
    if kept is not None and _unchanged(kept[1]):
        return kept[2]
    if _RECURSION.state.depth:
        return _translate(schema, open_records=open_records)
    built, read = _read_through(schema, open_records=open_records)
    if read is not None:
        held = _contents(read.values())
        with _TRANSLATED_LOCK:
            _TRANSLATED.pop(key, None)
            _TRANSLATED[key] = (schema, held, built)
            while len(_TRANSLATED) > _KEPT:
                del _TRANSLATED[next(iter(_TRANSLATED))]
    return built


def _translate(schema: object, *, open_records: bool = False) -> CompiledValidator:
    """Translate a vtjson-style schema spec into a valgebra validator.

    With ``open_records``, every dict in the subtree admits a key no clause of
    its own claims — vtjson's lax mode. A validator already built is returned
    unchanged, so a wrapper cannot reach inside one and the innermost mode
    stands, as it does in vtjson.

    A builtin is translated by its class, and no subclass of it, before any other
    question. Most of a schema is written in builtins, and none carries a hook, a
    name or metadata, so no question below can answer for one.

    Any other schema met twice in one translation is built once for each mode, since
    a caller writes a construct once and names it in many places. One built inside
    a fixpoint still being closed may hold its back edge, and vtjson asks a
    caller's own `wrapper` at each place, so neither is served again.
    """
    kind = type(schema)
    if kind is type and schema in _SCALAR:
        return _SCALAR[schema]
    if kind in _CONSTANTS:
        return _validator(schema)
    if kind in _BUILTIN:
        return _translate_container(schema, _BUILTIN[kind], open_records=open_records)
    state = _RECURSION.state
    key = (id(schema), open_records)
    known = state.built.get(key)
    if known is not None:
        return known[1]
    asked = state.asked
    built = _translate_other(schema, open_records=open_records)
    if state.read is not None and not state.targets and asked == state.asked:
        state.built[key] = (schema, built)
    return built


def _translate_other(schema: object, *, open_records: bool) -> CompiledValidator:
    """Translate a schema that is not a plain builtin, in the order vtjson asks."""
    itself = _deciding_itself(schema, open_records=open_records)
    if itself is not None:
        return itself
    named = _named_outright(schema, open_records=open_records)
    if named is not None:
        return named
    if isinstance(schema, type):
        return _translate_type(schema, open_records=open_records)
    container = _container_translator(schema)
    if container is not None:
        return _translate_container(schema, container, open_records=open_records)
    return _translate_leaf(schema, open_records=open_records)


def _arm(schema: object, *, open_records: bool) -> object:
    """Return ``schema`` as a part of a union, a record or a list is written.

    A constant and a builtin class stand as they are, and anything else translated:
    valgebra reads either for less than it takes to build a validator and read
    that, and a run of constants in a union as one `Literal`. A string is no such
    part of a subscription, `tuple["a"]`, which holds a forward reference there.
    """
    kind = type(schema)
    if kind in _CONSTANTS or (kind is type and schema in _CLASSES):
        return schema
    return _translate(schema, open_records=open_records)


def _meet(schemas: Sequence[object], *, open_records: bool) -> CompiledValidator:
    """Meet ``schemas``, a builtin class and its bounds as one refinement.

    `int` met with the values `ge(0)` admits is the set `Annotated[int, Ge(0)]`
    denotes. valgebra checks the second as one node, and a list of them by one loop,
    where it asks a meet of each item member by member. It builds no such node for a
    bound the class has no order or no length for, `ge("a")` or `size(1)` beside
    `int`, and that meet is built as it stands.
    """
    if schemas and type(schemas[0]) is type and schemas[0] in _SCALAR:
        narrowed_by: list[object] = []
        for bound in schemas[1:]:
            if type(bound) is not _Compiled or not bound._narrowed_by:  # noqa: SLF001
                break
            narrowed_by += bound._narrowed_by  # noqa: SLF001
        else:
            try:
                return _annotated_by(_SCALAR[schemas[0]], *narrowed_by)
            except NotImplementedError:
                pass
    return _intersect(
        *[_translate(schema, open_records=open_records) for schema in schemas]
    )


def _named_outright(schema: object, *, open_records: bool) -> CompiledValidator | None:
    """Translate a schema vtjson recognizes by what it is, or return `None`.

    vtjson asks these before what kind of thing a schema is. A `NewType` --
    anything carrying `__name__` and `__supertype__` -- and a `TypeAliasType`
    each stand for another schema, and vtjson reads the name as that schema by
    its own rules: a `float` admitting an `int`, an optional `"a?"` key. Handed
    to valgebra, the name is read by valgebra's rules, or called, which judges
    a `NewType`'s value by its truth.
    """
    if schema is Any:
        # vtjson names `Any` outright and admits everything, ahead of the class
        # arm, whose instance check would raise.
        return _anything
    if hasattr(schema, "__name__") and hasattr(schema, "__supertype__"):
        attribute = "__supertype__"
    elif _TYPE_ALIAS is not None and isinstance(schema, _TYPE_ALIAS):
        attribute = "__value__"
    else:
        return None

    def named(schema: object, *, open_records: bool) -> CompiledValidator:
        return _translate(getattr(schema, attribute), open_records=open_records)

    # A `type` statement may name itself, and is then a recursive schema, as a
    # container that holds itself is: the name is the back edge.
    return _translate_container(schema, named, open_records=open_records)


# vtjson recognizes `typing`'s alias class alone, which exists from 3.12.
# `typing_extensions` defines a class of its own on every supported release,
# and vtjson reads one as a callable, as `_unplaced` does.
_TYPE_ALIAS: type | None = getattr(typing, "TypeAliasType", None)


def _foreign_kind(schema: object) -> type | None:
    """Return the builtin a container schema written outside them reads as.

    `None` for a schema that is not a container at all. Text is excluded: a
    string is a sequence of strings, so reading one as a container descends
    forever.
    """
    if isinstance(schema, Mapping):
        return dict
    if isinstance(schema, Sequence) and not isinstance(schema, _TEXT):
        return list
    return None


def _translate_leaf(schema: object, *, open_records: bool) -> CompiledValidator:
    """Translate a leaf schema.

    A typing form, a predicate, or a constant — anything that is not a container.
    """
    metadata = getattr(schema, "__metadata__", None)
    if metadata is not None:
        # vtjson reads `Annotated[T, *rest]` as T and every one of `rest`, each a
        # schema in its own right, so a constant, a mapping, a class or a
        # sequence written there constrains the value as a construct does.
        # valgebra reads the metadata by its own protocol: a compiled validator,
        # or a callable that is not a class, meets the base, and a constant, a
        # mapping, a class or a sequence is metadata it drops. Translate each
        # item as a schema, under the base's strictness, and meet them all, or
        # those four kinds constrain nothing.
        return _meet(
            (schema.__origin__, *metadata),  # ty: ignore[missing-attribute]
            open_records=open_records,
        )
    origin = get_origin(schema)
    if origin is not None:
        # A subscripted generic — `list[int]`, `Literal["a", "b"]`, `int | str` —
        # is a schema valgebra reads directly. Several are also callable, and
        # calling one builds a container from the value rather than judging it:
        # `list[int]("a")` is `["a"]`, which a predicate reads as a pass.
        return _translated_generic(schema, origin, open_records=open_records)
    if callable(schema):
        return _translate_callable(schema)
    if isinstance(schema, float):
        return _near(schema)
    # Anything else is an exact-value constant matched by equality.
    return _constant(schema)


def _translate_callable(schema: Callable[..., object]) -> CompiledValidator:
    """Translate a callable written as a schema, by which kind it is."""
    if getattr(schema, "_vtjson_nullary", False):
        # A bare nullary construct, like vtjson's auto-instantiated bare class.
        return _translate(schema())
    if inspect.isfunction(schema) and "_vtjson_bare" in schema.__dict__:
        return schema.__dict__["_vtjson_bare"](schema)
    # A bare callable is a predicate over any value (the vtjson convention).
    return _called(schema)


# The generics whose arguments are schemas. Both spellings of a union are listed:
# before 3.14 `X | Y` and `Union[X, Y]` report different origins.
_PARAMETERIZED = (list, set, frozenset, tuple, dict, Union, UnionType)


def _translated_generic(
    schema: object, origin: object, *, open_records: bool
) -> CompiledValidator:
    """Translate a subscripted generic by the kind its origin names.

    vtjson asks what the origin is: a `Mapping` subclass gives a mapping over two
    arguments, any other `Container` subclass gives a collection over one, and
    the value must be an instance of the origin as well. The rule is not
    restricted to the builtins, so `Sequence[int]` and `deque[int]` are schemas.
    """
    if origin is tuple:
        # vtjson reads a tuple's arguments as it reads a tuple written out, so a
        # `...` among them and laxness over the positions after them read alike.
        return _translate_tuple(get_args(schema), open_records=open_records)
    if origin in _PARAMETERIZED:
        kind = _COUNTED.get(origin)
        if kind is not None:
            _arguments(schema, kind)
        return _validator(_translated_alias(schema, origin, open_records=open_records))
    if isinstance(origin, type):
        if issubclass(origin, Mapping):
            return _foreign_generic(schema, origin, dict, open_records=open_records)
        if issubclass(origin, Container):
            return _foreign_generic(schema, origin, list, open_records=open_records)
    if origin is Literal:
        # vtjson reads the arguments as those of a `union`, each a schema of its
        # own: a float a tolerance, a member of an enumeration that is a list a
        # list of schemas. valgebra reads each as the constant the typing spec
        # allows there.
        return _union(
            *[_arm(item, open_records=open_records) for item in get_args(schema)]
        )
    return _unplaced(schema)


def _unplaced(schema: object) -> CompiledValidator:
    """Translate a subscripted generic by the rule vtjson gives any other schema.

    vtjson has no rule for its origin, so it falls through to the rule for any
    other schema: a call for anything callable, and equality for the rest.
    valgebra is not asked first. It has a reading of its own for many of these,
    the set the typing spec gives the form, and that reading would replace the
    call: `Box[int]` for a generic dataclass, `Pair[int]` for an alias,
    `NotRequired[int]`, `Callable[[int], int]`.
    """
    if callable(schema):
        return _called(schema)
    # `P.args` and `P.kwargs` report `P` as their origin and are not callable,
    # so each is a constant: equal to the `args` of that `P` and to nothing
    # else. Read as a predicate, it is metadata valgebra drops, and the schema
    # admits every value.
    return _equal_to(schema)


def _foreign_generic(
    schema: object, origin: type, kind: type, *, open_records: bool
) -> CompiledValidator:
    """Translate a generic whose origin is a container class outside the builtins.

    valgebra builds its container nodes from the builtins, so the shape is
    decided by the equivalent builtin over a converted value and the origin by an
    atom beside it — as for a container schema written in a foreign class. A
    value that will not convert is not one the origin admits either.
    """
    arguments = _arguments(schema, kind)
    if kind is dict:
        key, value = (_translate(item, open_records=open_records) for item in arguments)
        inner = _validator({key: value})
    else:
        element = _translate(arguments[0], open_records=open_records)
        inner = _validator([element, ...])

    return _intersect(
        _instance_check(origin),
        _converted(inner, kind, _generic_name(origin, arguments)),
    )


def _converted(inner: CompiledValidator, kind: type, name: str) -> CompiledValidator:
    """Build the values ``inner`` admits once each is read as ``kind``.

    A value of ``kind`` itself is read as it is: a copy of it holds its items.
    """
    admits = inner.is_valid

    def check(obj: object) -> bool:
        try:
            return admits(obj if type(obj) is kind else kind(obj))
        except Exception:  # noqa: BLE001  (a value that will not convert is not one)
            return False

    return _predicate(check, name)


def _arguments(schema: object, kind: type) -> tuple[object, ...]:
    """Return a generic's arguments, refusing the wrong number as vtjson does.

    vtjson reads a `Mapping` origin over two arguments and any other
    `Container` origin over one, the builtins among them, and refuses the
    schema otherwise. ``kind`` is the builtin the origin reads as.
    """
    arguments = get_args(schema)
    if kind is dict and len(arguments) != _MAPPING_ARGUMENTS:
        msg = "Number of arguments of mapping is not two"
        raise SchemaError(msg)
    if kind is not dict and len(arguments) != 1:
        msg = "Number of arguments of Generic type is not one"
        raise SchemaError(msg)
    return arguments


# A mapping generic carries its key and its value, and nothing else.
_MAPPING_ARGUMENTS = 2

# The builtin origins whose arguments vtjson counts, by the kind each reads as.
# A tuple and a union take any number.
_COUNTED = {dict: dict, list: list, set: list, frozenset: list}


def _translated_alias(schema: object, origin: object, *, open_records: bool) -> object:
    """Rebuild a subscripted generic with each argument translated.

    Handing the form to valgebra whole would read its arguments by valgebra's own
    conventions, and a vtjson construct written inside one — `dict[str,
    Annotated[int, ge(0)]]` — is not one of those. Translating the arguments
    first is what carries the construct through.
    """
    if origin not in _PARAMETERIZED:
        return schema
    arguments = tuple(
        item if item is Ellipsis else _translate(item, open_records=open_records)
        for item in get_args(schema)
    )
    if origin in (Union, UnionType):
        # Built as a union of the translated arguments: a translated argument
        # is a validator, and `Union` of one is a form for valgebra to read.
        return _union(*arguments)
    # A subscriptable origin, since `_PARAMETERIZED` lists only those.
    return origin[arguments]  # ty: ignore[not-subscriptable]


# Text is a sequence of text, so reading one as a container schema descends
# forever. vtjson raises `RecursionError` on a `UserString` schema for that
# reason; this stops before the same edge rather than following it there.
_TEXT = (str, bytes, bytearray, UserString)


def _foreign_container(
    schema: object,
    kind: type,
    *,
    open_records: bool,
) -> CompiledValidator:
    """Translate a container schema whose class is not one valgebra builds from.

    vtjson dispatches a container on its abstract kind and then demands the value
    be the literal's own class, so a `UserDict` schema reads as a mapping and
    admits only a `UserDict`. valgebra's mapping and sequence nodes are built
    from the builtins, so the shape is decided by the equivalent builtin schema
    over a converted value, and the class by an atom beside it.
    """
    inner = _translate(kind(schema), open_records=open_records)
    return _intersect(
        _instance_check(type(schema)), _converted(inner, kind, _to_name(type(schema)))
    )


def _translate_type(schema: type, *, open_records: bool = False) -> CompiledValidator:
    scalar = _SCALAR.get(schema)
    if scalar is not None:
        return scalar
    if hasattr(schema, "_is_protocol"):
        # A Protocol names attributes and their types, and vtjson checks both
        # without an instance check. `runtime_checkable` decides nothing here: it
        # governs `isinstance`, which only asks whether an attribute is present.
        # valgebra reads the class as the record of every member it declares,
        # holding a method to a callable and a property to its getter's return
        # annotation, and refuses a `ClassVar` member; vtjson reads the type
        # hints alone, so the attribute schema is built from those here.
        return _structural(schema, as_dict=False, open_records=open_records)
    if issubclass(schema, tuple) and hasattr(schema, "_fields"):
        # A NamedTuple is a tuple whose hints describe its attributes, and vtjson
        # demands both halves and neither class. So a different NamedTuple
        # declaring the same field belongs, a wider one belongs, and a bare
        # `namedtuple` — which declares no hints — admits every tuple.
        return _intersect(
            _validator(tuple),
            _structural(schema, as_dict=False, open_records=open_records),
        )
    # Any other class is an instance check, which is what vtjson gives a plain
    # type. valgebra reads an Enum the same way, so it translates directly; a
    # `TypedDict` and a dataclass are the declarations the two read
    # differently, and `_structural` and `_instance_check` say how.
    if is_typeddict(schema):
        return _structural(schema, as_dict=True, open_records=open_records)
    return _instance_check(schema)


def _instance_check(schema: type) -> CompiledValidator:
    """Translate a class vtjson reads as an instance check and nothing more.

    `instance_of` is that set in valgebra: the class's instances, whatever their
    fields hold. `Validator` would read a dataclass as the class met with a
    record of its fields, where an instance whose field holds another type, or
    was never set, is no member; vtjson admits it.
    """
    try:
        return _instance_of(schema)
    except Exception:  # noqa: BLE001  (vtjson reads no part of a class valgebra could not)
        # vtjson asks `isinstance` of the class and nothing else, so whatever
        # valgebra cannot read in it decides nothing there. valgebra builds no
        # node for the bare `typing.Union`, which from 3.14 is the class of
        # every union object and which it reads as the typing form.
        return _predicate(lambda obj: isinstance(obj, schema), _to_name(schema))


# The plain builtins carry no demand beyond their kind. Any other class a
# container schema is written in narrows the contract to that class.
_PLAIN = (dict, list, tuple, set)


def _of_own_class(schema: object, structure: CompiledValidator) -> CompiledValidator:
    """Narrow ``structure`` to the class ``schema`` is written in.

    vtjson reads a container schema for its shape and then requires the value to
    be an instance of the literal's own type, so an ``OrderedDict`` schema admits
    no plain ``dict``. A `frozenset` schema is uninhabited under that rule, since
    the set shape wants a ``set`` and the class wants a ``frozenset``.
    """
    kind = type(schema)
    if kind in _PLAIN:
        return structure
    return _intersect(structure, _instance_check(kind))


def _translate_list(
    schema: list[object], *, open_records: bool = False
) -> CompiledValidator:
    # vtjson: a trailing `...` repeats the element just before it, so `[T, ...]`
    # is a homogeneous list and `[A, ..., Z, ...]` is a fixed prefix then the last
    # element repeated; `[A, B, C]` is a fixed-length positional list; `[]`
    # matches only the empty list. valgebra's native list form expresses each.
    # vtjson drops every `...` before reading the rest, so one anywhere else
    # denotes no position, and `[...]` repeats `object`.
    declared = [
        _arm(item, open_records=open_records) for item in schema if item is not Ellipsis
    ]
    if schema and schema[-1] is Ellipsis:
        # Every position is declared by the repeat, so laxness has nothing to free.
        repeated = declared if len(schema) > 1 else [_anything]
        # vtjson indexes the last element here, and `[..., ...]` has none.
        return _of_own_class(schema, _validator([*repeated[:-1], repeated[-1], ...]))
    if open_records:
        # A sequence declares positions the way a record declares keys: laxly the
        # ones it does not declare are free, so an unconstrained element repeats
        # after the declared prefix.
        return _of_own_class(schema, _validator([*declared, _anything, ...]))
    return _of_own_class(schema, _fixed_sequence(*declared))


def _translate_tuple(
    schema: tuple[object, ...], *, open_records: bool = False
) -> CompiledValidator:
    # vtjson reads a trailing `...` as it does for lists: the element before it
    # repeats after a fixed prefix. valgebra's frontend expresses every tuple
    # shape, so `(T, ...)`, the prefix form `(A, B, ...)`, and the fixed-length
    # `(A, B, C)` all translate. The subscription drives the frontend at runtime,
    # not as a static type. vtjson drops every `...` before reading the rest, as
    # it does for a list.
    fixed = tuple(
        _translate(item, open_records=open_records)
        for item in schema
        if item is not Ellipsis
    )
    if schema and schema[-1] is Ellipsis:
        repeated = fixed if len(schema) > 1 else (_anything,)
        # vtjson indexes the last element here, and `(..., ...)` has none.
        args = (*repeated[:-1], repeated[-1], Ellipsis)
        return _of_own_class(schema, _validator(tuple[args]))  # ty: ignore[invalid-type-form]
    # valgebra reads a fixed-length tuple as the subscription `tuple[A, B]`, not a
    # tuple literal, so build the generic alias from the translated elements.
    if open_records:
        # As for a list: the positions the tuple does not declare are free.
        free = (*fixed, _anything, Ellipsis)
        return _of_own_class(schema, _validator(tuple[free]))  # ty: ignore[invalid-type-form]
    return _of_own_class(schema, _validator(tuple[fixed]))  # ty: ignore[invalid-type-form]


def _translate_set(
    schema: AbstractSet[object], *, open_records: bool = False
) -> CompiledValidator:
    # vtjson reads a set schema as "every element matches one of these schemas":
    # a single element is homogeneous, several union, and the empty set `set()`
    # matches only the empty set. valgebra expresses each as a set of the union
    # of the element schemas (an empty union is the uninhabited element type, so
    # `set()` becomes the set whose only member is the empty set).
    #
    # vtjson validates every member strictly whatever mode is in force, so
    # laxness stops at the set and a member's undeclared positions stay refused.
    del open_records
    element = _union(*[_arm(item, open_records=False) for item in schema])
    return _of_own_class(schema, _validator(set[element]))  # ty: ignore[invalid-type-form]


def _translate_dict(
    schema: dict[object, object], *, open_records: bool = False
) -> CompiledValidator:
    if not _spelled_as_fields(schema):
        return _translate_clauses(schema, open_records=open_records)
    record: dict[object, object] = {
        # Most fields hold a class, and asking that here spares a call for each.
        key: value
        if type(value) is type and value in _CLASSES
        else _arm(value, open_records=open_records)
        for key, value in schema.items()
    }
    if open_records:
        # valgebra asks a catch-all of the keys no field names, which are the ones
        # laxness frees: in a schema of no key at all, every one.
        record[_anything] = _anything
    return _of_own_class(schema, _validator(record))


def _translate_clauses(
    schema: dict[object, object], *, open_records: bool
) -> CompiledValidator:
    """Translate a dict schema holding a key valgebra's literal does not spell.

    Whether a key is a constant, a clause or a name spelled twice is asked of each
    of them, where a record of plain names needs no such question.
    """
    # A key valgebra's dict literal can spell is a record field; every other
    # key is a clause keyed by its own schema -- a key schema constraining the
    # keys it matches, or a constant matching itself, which the mapping must
    # also carry. valgebra's native dict form combines both -- named fields
    # plus one or more key-pattern catch-all clauses -- so records, single
    # mappings, multi-clause maps, and a record mixed with a catch-all all
    # translate uniformly.
    #
    # vtjson looks a constant up in the mapping, so a float written as a key is that
    # float, where one written as a value, or inside a key schema, is a tolerance.
    entries = _entries(schema)
    catch_alls = {
        index: (
            _translate(entry.key) if entry.is_schema else _constant(entry.key),
            _arm(entry.value, open_records=open_records),
        )
        for index, entry in enumerate(entries)
        if not entry.is_field
    }
    translated: dict[object, object] = {}
    fields: dict[str, object] = {}
    for index, entry in enumerate(entries):
        if not entry.is_field:
            pattern, clause = catch_alls[index]
            # vtjson holds each clause apart and admits a key any of them admits,
            # and two keys may build one validator, which a dict would collapse.
            earlier = translated.get(pattern)
            translated[pattern] = clause if earlier is None else _union(earlier, clause)
            continue
        # vtjson admits a key when *any* clause claiming it admits the value, so
        # a field its own catch-alls also claim has more than one way to pass.
        # Which catch-alls claim a literal key is settled here, not per value.
        #
        # The text of the key is what a mapping is asked for, whatever `str` gives:
        # a member of an enumeration of strings gives its own name.
        name = str.__str__(entry.key)
        field = _arm(entry.value, open_records=open_records)
        alternatives = [
            clause for pattern, clause in catch_alls.values() if pattern.is_valid(name)
        ]
        joined = _union(field, *alternatives) if alternatives else field
        # valgebra strips one trailing `?` as the optional mark.
        fields[name if entry.required else f"{name}?"] = joined
    structure = None
    if not any(map(_is_unspelled, schema)):
        translated.update(fields)
        if open_records:
            translated[_unclaimed_key(catch_alls)] = _anything
        structure = _spelled(translated)
    if structure is None:
        structure = _clauses_beside_the_mapping(
            fields,
            [
                (entries[index].key, pattern, clause)
                for index, (pattern, clause) in catch_alls.items()
            ],
            open_records=open_records,
        )
    built = _of_own_class(schema, structure)
    carried = tuple(
        entry.key
        for entry in entries
        if entry.required and not entry.is_field and not entry.is_schema
    )
    return _intersect(built, _carries(carried)) if carried else built


def _spelled(translated: dict[object, object]) -> CompiledValidator | None:
    """Build the native form of a mapping, or `None` where a key has no spelling."""
    try:
        return _validator(translated)
    except NotImplementedError:
        return None


def _is_unspelled(key: object) -> bool:
    """Whether ``key`` is a clause valgebra's dict literal is known not to spell.

    valgebra keys a clause by a type, a `Literal`, or a `str` narrowed by a pattern or
    a length, and reads clauses whose keys overlap as a disjunction, as vtjson does.
    `intersect(str, size(...))` reaches it as that `str` narrowed by a length, so its
    dict keeps the native form. A `regex` and a `glob` are predicates, since vtjson's
    dialects are `re`'s and `pathlib`'s, and `interval`, the order bounds and `size`
    alone narrow `object`, not `str`. valgebra's advice for such a key is to check it
    *beside* the mapping rather than inside it. It refuses any other key it cannot
    spell, which takes longer than telling one here.
    """
    return type(key) is _Compiled and (
        key._matches is not None or bool(key._narrowed_by)  # noqa: SLF001
    )


def _spelled_as_fields(schema: dict[object, object]) -> bool:
    r"""Whether valgebra's dict literal reads each key of ``schema`` as vtjson does.

    Both read a string as a field and a trailing `?` as the optional mark. They part
    where vtjson reads `\?` as a literal `?`, and where one name is spelled twice.
    """
    if not set(map(type, schema)) <= {str}:
        return False
    names = typing.cast("dict[str, object]", schema)
    if "?" not in "".join(names):
        return True
    return not any(
        key.endswith("?") and (key.endswith("\\?") or key[:-1] in names)
        for key in names
    )


class _Entry(NamedTuple):
    """One key of a dict schema, as vtjson reads it."""

    key: object
    required: bool
    value: object
    is_schema: bool

    @property
    def is_field(self) -> bool:
        """Whether valgebra's dict literal can name this key as a field.

        Every trailing `?` is the literal's optional mark, so a string is a
        field unless it is required and ends in one: that key has no spelling,
        and is a clause keyed by its own text instead.
        """
        return (
            not self.is_schema
            and isinstance(self.key, str)
            and not (self.required and self.key.endswith("?"))
        )


def _entries(schema: dict[object, object]) -> list[_Entry]:
    """Return ``schema``'s keys as vtjson's dict reads them, in their order.

    vtjson reads each key for the key it spells and whether it is optional, and
    then reads the key itself: a constant is a key the mapping carries, and
    anything else a clause over the keys it matches, which no optional mark
    reaches. A constant spelled twice -- `"a"` beside `"a?"` -- is one key,
    required if either spelling says so, holding the schema written last, as
    vtjson's dict holds it.
    """
    entries: list[_Entry] = []
    constants: dict[object, int] = {}
    for spelling, value in schema.items():
        key, optional = _read_key(spelling)
        if _is_key_schema(key):
            entries.append(_Entry(key, required=False, value=value, is_schema=True))
            continue
        index = constants.get(key)
        if index is None:
            constants[key] = len(entries)
            entries.append(
                _Entry(key, required=not optional, value=value, is_schema=False)
            )
            continue
        required = entries[index].required or not optional
        entries[index] = _Entry(
            entries[index].key, required=required, value=value, is_schema=False
        )
    return entries


_K = TypeVar("_K")


class optional_key(Generic[_K]):  # noqa: N801  (vtjson's name)
    """Mark a key optional, in a dict schema or in `fields`, as vtjson's does.

    A string key says the same with a trailing `?`. The key is taken as
    written, so `optional_key("a?")` is the optional key `a?`, and a key of any
    other type is a constant the mapping may lack. ``_optional=False`` declares
    the key required, which is the spelling a required string ending in `?`
    has. Two of them are equal when their keys are, whatever each says of
    presence, as vtjson's compare.
    """

    __slots__ = ("key", "optional")

    # Declared as vtjson's are: before 3.12 a generic class carries `_is_protocol`,
    # and vtjson reads one written bare as a schema by these hints.
    key: _K
    optional: bool
    __name__: str

    def __init__(self, key: _K, _optional: bool = True) -> None:  # noqa: FBT001, FBT002
        self.key = key
        self.optional = _optional

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, optional_key):
            return False
        return self.key == other.key

    def __hash__(self) -> int:
        return hash(self.key)


def _read_key(key: object) -> tuple[object, bool]:
    r"""Return the key ``key`` spells and whether it is optional, as vtjson reads it.

    vtjson's `_canonize_key`: a trailing `?` marks a string optional and is
    dropped, and a `\?` ending a string longer than two characters is a
    literal `?` ending a required one, so `\?` alone is the optional key `\`.
    `optional_key` says it for a key of any type.
    """
    if isinstance(key, optional_key):
        return key.key, key.optional
    if isinstance(key, str) and key.endswith("?"):
        if len(key) > 2 and key[-2] == "\\":  # noqa: PLR2004  (vtjson's test)
            return f"{key[:-2]}?", False
        return key[:-1], True
    return key, False


def _clauses_beside_the_mapping(
    fields: dict[str, object],
    catch_alls: list[tuple[object, CompiledValidator, object]],
    *,
    open_records: bool,
) -> CompiledValidator:
    """Build a dict check with its key clauses run beside the mapping.

    The reading is the one the native form gives: a declared field decides its
    own value, a key some clause claims belongs when **any** claiming clause
    admits its value, and a key no clause claims belongs only under laxness.
    ``fields`` are the native form's own, so valgebra decides every named key,
    and Python is asked of the others alone. Each clause is the key as written,
    the pattern it builds, and the schema of its values.
    """
    names = frozenset([name.removesuffix("?") for name in fields] if fields else ())
    if len(catch_alls) == 1 and not open_records:
        return _one_clause(fields, names, *catch_alls[0])
    asked = [
        (key, pattern, _validator(clause).is_valid)
        for key, pattern, clause in catch_alls
    ]
    clauses = [(pattern.is_valid, admits) for _, pattern, admits in asked]
    of_text = [(_asked_of_text(key, pattern), admits) for key, pattern, admits in asked]

    def admitted(key: object, value: object) -> bool:
        # No clause claims the key: laxness excuses it and strictness refuses it,
        # which is what the unclaimed-key clause of the native form says.
        free = open_records
        for matches, admits in of_text if type(key) is str else clauses:
            if matches(key):
                if admits(value):
                    return True
                free = False
        return free

    def claimed(obj: dict[object, object]) -> bool:
        try:
            for key, value in obj.items():
                if not (key in names and isinstance(key, str)) and not admitted(
                    key, value
                ):
                    return False
        except Exception:  # noqa: BLE001  (a mapping that cannot answer is not one)
            return False
        return True

    return _predicate(
        claimed, _to_name(dict), kind=_validator({**fields, _anything: _anything})
    )


def _asked_of_text(key: object, pattern: CompiledValidator) -> Callable[[Any], object]:
    """Return what decides a string under ``pattern``, the schema ``key`` builds.

    A `regex` is asked by its method of `re`, which raises on any other value, and a
    `glob` by its check.
    """
    matches = key._matches if type(key) is _Compiled else None  # noqa: SLF001
    return pattern.is_valid if matches is None else matches


def _one_clause(
    fields: dict[str, object],
    names: frozenset[str],
    key: object,
    pattern: CompiledValidator,
    clause: object,
) -> CompiledValidator:
    """Build the dicts whose every key is a ``pattern`` or one of ``names``.

    One clause claims every key no field names, so the keys and the values are asked
    apart, and valgebra asks the values. A name the clause claims too stays among the
    keys it is asked of, since a key may equal that name and be no text.
    """
    matches = _asked_of_text(key, pattern)
    names = frozenset(filterfalse(matches, names)) if names else names
    named = names.__contains__

    def check(obj: dict[object, object]) -> bool:
        try:
            # A `regex` raises on a key that is no text, and so refuses it.
            return all(map(matches, filterfalse(named, obj) if names else obj))
        except Exception:  # noqa: BLE001  (a mapping that cannot answer is not one)
            return False

    return _predicate(
        check, _to_name(dict), kind=_validator({**fields, _anything: clause})
    )


def _unclaimed_key(
    catch_alls: dict[int, tuple[CompiledValidator, object]],
) -> CompiledValidator:
    """Build the key schema for the keys no clause claims.

    Laxness excuses a key **no** clause matches, so the permissive clause is the
    complement of the ones that do. Giving it every key instead would free the
    keys the schema was written to constrain. A field needs no part in it, since
    valgebra asks a catch-all only of the keys no field names.
    """
    return _complement(_union(*(pattern for pattern, _ in catch_alls.values())))


def _is_key_schema(key: object) -> bool:
    """Whether a non-string dict key constrains other keys rather than being one.

    vtjson compiles a key and reads it as a key the value must carry only where
    that gives a constant, so `{1: str}` says the mapping has a `1`, and anything
    with a rule of its own is a clause over the keys it matches: `{int: str}`
    says nothing about a mapping with no int key, and neither does `{int | None:
    str}` or `{b"a": str}`, since bytes are a sequence and only text is exempt.
    """
    if isinstance(key, type):
        return True
    if isinstance(key, Sequence):
        return not isinstance(key, str)
    return (
        isinstance(key, (CompiledValidator, _Waiting, wrapper, AbstractSet, Mapping))
        or callable(key)
        or hasattr(key, "__validate__")
        or (_TYPE_ALIAS is not None and isinstance(key, _TYPE_ALIAS))
        or get_origin(key) in (Union, UnionType)
    )


def _carrying(keys: tuple[object, ...]) -> FunctionType:
    """Return the question whether a value is a mapping holding each of ``keys``."""

    def check(obj: object) -> bool:
        # A dict is a `Mapping`, and asking its class spares asking the ABC.
        if type(obj) is not dict and not isinstance(obj, Mapping):
            return False
        try:
            for key in keys:
                if key not in obj:
                    return False
        except Exception:  # noqa: BLE001  (a mapping that cannot answer has no such key)
            return False
        return True

    return check


def _carries(keys: tuple[object, ...]) -> CompiledValidator:
    """Build the schema of mappings carrying every one of ``keys``.

    valgebra names a record's fields with strings, so a declared key of any other
    type is a clause plus this presence check — the clause decides the value, and
    this decides that there is one.
    """
    return _predicate(
        _carrying(keys), f"keys({','.join(_to_name(key) for key in keys)})"
    )


# The translator of each builtin container, by the class itself.
_BUILTIN: dict[type, Callable[..., CompiledValidator]] = {
    dict: _translate_dict,
    list: _translate_list,
    tuple: _translate_tuple,
    set: _translate_set,
}
