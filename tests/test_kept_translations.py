"""A schema `validate` and `safe_cast` translated is kept, and read again once changed.

vtjson compiles the schema on every call, so a schema a caller changes in place
between two calls is read as it stands at each. The layer keeps a translation for
the schema it was made from, and these hold that a change in place, wherever it
sits, is read again, as vtjson reads it, and that a schema nothing changed is not
translated twice.
"""

from __future__ import annotations

import sys
import threading
import typing
from collections import UserDict
from collections.abc import Sequence
from typing import TYPE_CHECKING, Annotated, Any, NewType, Protocol, TypedDict

import pytest
import vtjson as vt

import vtjson_compat as vg
from vtjson_compat import _translate as translation

if TYPE_CHECKING:
    from collections.abc import Callable


def _accepts(library: Any, schema: object, obj: object) -> bool:
    try:
        library.validate(schema, obj)
    except (vt.ValidationError, vg.ValidationError):
        return False
    return True


def _cast(schema: object, obj: object) -> bool:
    try:
        vg.safe_cast(schema, obj)
    except vg.ValidationError:
        return False
    return True


# Each row: a schema built by one library, a value, and a change made in place
# that moves the value's verdict.
_CHANGES: list[tuple[str, Callable[[Any], object], object, Callable[[Any], None]]] = [
    (
        "a field's schema replaced",
        lambda _m: {"a": int},
        {"a": 1},
        lambda schema: schema.__setitem__("a", str),
    ),
    (
        "a key added",
        lambda _m: {"a": int},
        {"a": 1},
        lambda schema: schema.__setitem__("b", int),
    ),
    (
        "a record inside a list",
        lambda _m: [{"a": int}, ...],
        [{"a": 1}],
        lambda schema: schema[0].__setitem__("a", str),
    ),
    (
        "a list's item",
        lambda _m: [int, ...],
        [1],
        lambda schema: schema.__setitem__(0, str),
    ),
    (
        "a record inside lax",
        lambda m: {"lax": m.lax(fields := {"a": int}), "fields": fields},
        {"a": 1},
        lambda held: held["fields"].__setitem__("a", str),
    ),
    (
        "a record inside intersect",
        lambda m: {"both": m.intersect(fields := {"a": int}, dict), "fields": fields},
        {"a": 1},
        lambda held: held["fields"].__setitem__("a", str),
    ),
]


class _Holder:
    """An object whose attribute a structural schema reads."""

    def __init__(self, k: object) -> None:
        self.k = k


def _hinted(base: Any, fields: object) -> type:
    """Return a structural class whose one hint holds ``fields`` in its metadata."""
    hints = {"k": Annotated[object, fields]}
    if base is TypedDict:
        return TypedDict("_Hinted", hints)
    return type("_Hinted", (base,), {"__annotations__": hints})


def _alias(_module: Any, fields: object) -> object:
    """Return the name a `type` statement gives ``fields``."""
    made: Any = typing.TypeAliasType
    return made("_Alias", fields)


# Each row: a place a schema holds a container, and the value that reaches it.
_PLACES: list[Any] = [
    pytest.param(lambda _m, d: d, lambda v: v, id="on its own"),
    pytest.param(lambda _m, d: Annotated[object, d], lambda v: v, id="metadata"),
    pytest.param(lambda _m, d: Annotated[d, dict], lambda v: v, id="a base"),
    pytest.param(
        lambda _m, d: list[Annotated[object, d]], lambda v: [v], id="a list's argument"
    ),
    pytest.param(
        lambda _m, d: dict[str, Annotated[object, d]],
        lambda v: {"k": v},
        id="a dict's argument",
    ),
    pytest.param(
        lambda _m, d: Annotated[object, d] | None, lambda v: v, id="a union's argument"
    ),
    pytest.param(
        lambda _m, d: Sequence[Annotated[object, d]],
        lambda v: [v],
        id="a foreign generic's argument",
    ),
    pytest.param(lambda _m, d: NewType("_N", d), lambda v: v, id="a NewType"),  # ty: ignore[invalid-newtype]
    pytest.param(
        _alias,
        lambda v: v,
        id="an alias",
        marks=pytest.mark.skipif(
            sys.version_info < (3, 12), reason="the alias class is 3.12"
        ),
    ),
    pytest.param(
        lambda _m, d: _hinted(TypedDict, d), lambda v: {"k": v}, id="a TypedDict's hint"
    ),
    pytest.param(lambda _m, d: _hinted(Protocol, d), _Holder, id="a Protocol's hint"),
    pytest.param(lambda m, d: m.protocol(_hinted(Protocol, d)), _Holder, id="protocol"),
    pytest.param(lambda m, d: m.fields({"k": d}), _Holder, id="fields"),
    pytest.param(lambda m, d: m.cond((dict, d)), lambda v: v, id="cond"),
    pytest.param(lambda m, d: m.filter(dict, d), lambda v: v, id="filter"),
    pytest.param(lambda m, d: m.union(d, None), lambda v: v, id="union"),
    pytest.param(
        lambda _m, d: UserDict(k=d), lambda v: UserDict(k=v), id="a foreign mapping"
    ),
    pytest.param(lambda _m, d: (d,), lambda v: (v,), id="a tuple"),
]


def _by_isinstance(library: Any, schema: object) -> Callable[[object], bool]:
    """Return the question a type made once over ``schema`` answers at each call."""
    made = library.make_type(schema)
    return lambda obj: isinstance(obj, made)


@pytest.mark.parametrize(("place", "lift"), _PLACES)
def test_a_container_is_read_again_wherever_the_schema_holds_it(
    place: Callable[[Any, object], object], lift: Callable[[object], object]
) -> None:
    """A change in place reaches the next call, as vtjson compiles at each."""
    verdicts = {}
    for library in (vt, vg):
        fields: dict[str, object] = {"a": int}
        schema = place(library, fields)
        asked = _by_isinstance(library, schema)
        obj = lift({"a": 1})
        before = (_accepts(library, schema, obj), asked(obj))
        fields["a"] = str
        verdicts[library] = (before, (_accepts(library, schema, obj), asked(obj)))
    assert verdicts[vt] == ((True, True), (False, False))
    assert verdicts[vg] == verdicts[vt]


@pytest.mark.parametrize(
    "spell",
    [lambda _m, kind: (kind,), lambda m, kind: m.compile(kind)],
    ids=["a tuple", "a compiled schema"],
)
def test_a_part_replaced_by_one_at_its_address_is_read_again(
    spell: Callable[[Any, object], object],
) -> None:
    """A part freed and one built in its place may share an identity."""
    for _ in range(50):
        schema = {"a": spell(vg, int)}
        obj = {"a": (1,) if isinstance(schema["a"], tuple) else 1}
        assert _accepts(vg, schema, obj)
        del schema["a"]
        schema["a"] = spell(vg, str)
        assert not _accepts(vg, schema, obj)


@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("nested", [False, True], ids=["alone", "in a record"])
def test_a_compiled_schema_is_the_schema_that_was_compiled(
    nested: bool,  # noqa: FBT001
    strict: bool,  # noqa: FBT001
) -> None:
    """A change after `compile` reaches neither mode, whichever is built first."""
    verdicts = []
    for library in (vt, vg):
        inner: dict[str, object] = {"b": int}
        fields = {"a": int, "in": inner, "all": [int, ...]}
        compiled = library.compile(fields)
        inner["b"] = str
        fields["a"] = str
        fields["all"][0] = str  # ty: ignore[invalid-assignment]
        member: object = {"a": 1, "in": {"b": 2}, "all": [3]}
        wider: object = {"a": 1, "in": {"b": 2, "c": 3}, "all": [3]}
        schema: object = {"k": compiled} if nested else compiled
        row = []
        for obj in (member, wider):
            value = {"k": obj} if nested else obj
            try:
                library.validate(schema, value, strict=strict)
            except (vt.ValidationError, vg.ValidationError):
                row.append(False)
            else:
                row.append(True)
        verdicts.append(row)
    assert verdicts == [[True, not strict]] * 2


def test_a_translation_outside_a_call_holds_no_schema() -> None:
    """A construct asked by itself leaves nothing of its schema in the thread."""
    assert vg.union({"a": int}, None).is_valid({"a": 1})
    assert translation._recursion().read is None  # noqa: SLF001


def _schema(built: object) -> object:
    """Return the schema a row validates against: a construct's, where it holds one."""
    if isinstance(built, dict) and ("lax" in built or "both" in built):
        return built.get("lax", built.get("both"))
    return built


@pytest.mark.parametrize(
    ("build", "obj", "change"),
    [row[1:] for row in _CHANGES],
    ids=[row[0] for row in _CHANGES],
)
def test_a_schema_changed_in_place_is_read_again(
    build: Callable[[Any], object], obj: object, change: Callable[[Any], None]
) -> None:
    """Each engine reads the schema as it stands at each call, before and after."""
    held = {"vtjson": build(vt), "layer": build(vg)}
    before = (
        _accepts(vt, _schema(held["vtjson"]), obj),
        _accepts(vg, _schema(held["layer"]), obj),
    )
    assert before == (True, True)
    assert _cast(_schema(held["layer"]), obj)
    change(held["vtjson"])
    change(held["layer"])
    after = (
        _accepts(vt, _schema(held["vtjson"]), obj),
        _accepts(vg, _schema(held["layer"]), obj),
    )
    assert after == (False, False)
    assert not _cast(_schema(held["layer"]), obj)


def test_a_schema_nothing_changed_is_translated_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The second call on the same schema translates nothing."""
    calls = []
    original = translation._translate  # noqa: SLF001

    def counted(schema: object, **how: Any) -> object:
        calls.append(schema)
        return original(schema, **how)

    monkeypatch.setattr(translation, "_translate", counted)
    schema = {"a": int, "b": [str, ...]}
    vg.validate(schema, {"a": 1, "b": ["x"]})
    first = len(calls)
    vg.validate(schema, {"a": 2, "b": []})
    vg.safe_cast(schema, {"a": 3, "b": ["y"]})
    assert first > 0
    assert len(calls) == first


def _alternating(library: Any) -> object:
    """Return a caller's wrapper reading another schema at each `__compile__`."""

    class Alternating(library.wrapper):
        def __init__(self) -> None:
            self.calls = 0

        def __compile__(self, _deferred_compiles: object = None) -> object:
            self.calls += 1
            return library.compile(int if self.calls % 2 else str)

    return Alternating()


@pytest.mark.parametrize("library", [vt, vg], ids=["vtjson", "layer"])
def test_a_callers_wrapper_is_compiled_on_every_call(library: Any) -> None:
    """Each engine asks a wrapper's `__compile__` on every call."""
    schema = _alternating(library)
    assert [_accepts(library, schema, 1), _accepts(library, schema, 1)] == [True, False]


def test_the_table_keeps_at_most_its_bound() -> None:
    """Fresh schemas, one a call, keep no more translations than the bound."""
    bound = translation._KEPT  # noqa: SLF001
    for width in range(2 * bound):
        vg.validate({f"k{width}": int}, {f"k{width}": 1})
    assert len(translation._TRANSLATED) <= bound  # noqa: SLF001


def test_threads_share_the_table() -> None:
    """Threads validating one schema and fresh ones at once each read their own."""
    shared = {"a": int}
    failures: list[BaseException] = []

    def work(offset: int) -> None:
        try:
            for step in range(200):
                assert _accepts(vg, shared, {"a": step})
                fresh = {f"k{offset}-{step}": str}
                assert _accepts(vg, fresh, {f"k{offset}-{step}": "x"})
                assert not _accepts(vg, fresh, {f"k{offset}-{step}": 1})
        except BaseException as exc:  # noqa: BLE001  (reported by the main thread)
            failures.append(exc)

    threads = [threading.Thread(target=work, args=(offset,)) for offset in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not failures
    assert len(translation._TRANSLATED) <= translation._KEPT  # noqa: SLF001
