"""A key claimed by more than one clause belongs if any one of them admits it.

vtjson decides a dict key by trying every clause whose *key* applies to it — the
named field, if the key is declared, and each catch-all whose key schema matches
— and accepting as soon as one clause's value schema does. A named key that also
falls under a catch-all therefore has two ways to pass, not one.

Whether a catch-all claims a *literal* key is decidable when the schema is
built, so these rows exercise a translation-time question, not a per-value one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any, NewType

import pytest
import vtjson as vt

import vtjson_compat as vg

if TYPE_CHECKING:
    from collections.abc import Callable


def _decide(module: Any, schema: object, obj: object) -> str:
    """Return ``module``'s verdict on ``obj`` against ``schema``."""
    try:
        module.validate(schema, obj)
    except module.ValidationError:
        return "reject"
    return "accept"


def _hex_key(module: Any) -> object:
    """Return a key schema claiming a 24-character hex id and nothing else."""
    return module.regex("[0-9a-f]{24}")


ID = "0" * 24

# A label, a builder run once per library, and the objects to probe.
ROWS: list[tuple[str, Callable[[Any], object], list[object]]] = [
    # The named key is claimed by the catch-all too, so its value may satisfy
    # either clause.
    (
        "named key under a catch-all",
        lambda m: {"name": str, str: int},  # noqa: ARG005
        [
            {"name": "x"},
            {"name": 5},
            {"name": 1.5},
            {"name": 5, "k": 1},
            {"name": "x", "k": "bad"},
        ],
    ),
    # Optionality of the named key does not change the rule.
    (
        "optional key under a catch-all",
        lambda m: {"a?": str, str: int},  # noqa: ARG005
        [{"a": "x"}, {"a": 5}, {"a": 1.5}, {}],
    ),
    # No overlap: the pattern does not claim the literal key, so there is no
    # second chance and the named clause decides alone.
    (
        "named key outside the catch-all",
        lambda m: {"last_run": str, _hex_key(m): int},
        [
            {"last_run": "x"},
            {"last_run": 5},
            {"last_run": "x", ID: 1},
            {"last_run": "x", ID: "bad"},
        ],
    ),
    # Two catch-alls claim the same key; either may admit the value.
    (
        "two overlapping catch-alls",
        lambda m: {str: int, m.regex("a.*"): str},
        [{"abc": 1}, {"abc": "hello"}, {"abc": 1.5}, {"zzz": "hello"}, {"zzz": 1}],
    ),
    # A named key claimed by two catch-alls has three clauses to satisfy.
    (
        "named key under two catch-alls",
        lambda m: {"abc": bytes, str: int, m.regex("a.*"): str},
        [{"abc": b"x"}, {"abc": 1}, {"abc": "hello"}, {"abc": 1.5}],
    ),
    # The fishtest shape: a named key that the id pattern does not claim.
    (
        "record plus id catch-all",
        lambda m: {_hex_key(m): bool, "last_run": _hex_key(m)},
        [{ID: True, "last_run": ID}, {ID: True}, {"last_run": ID}, {ID: 5}],
    ),
]


@pytest.mark.parametrize(("label", "build", "objects"), ROWS, ids=[r[0] for r in ROWS])
def test_a_key_belongs_if_any_applicable_clause_admits_it(
    label: str,
    build: Callable[[Any], object],
    objects: list[object],
) -> None:
    """Every probe reaches the same verdict under both libraries."""
    reference, layer = build(vt), build(vg)
    divergences = [
        (obj, _decide(vt, reference, obj), _decide(vg, layer, obj))
        for obj in objects
        if _decide(vt, reference, obj) != _decide(vg, layer, obj)
    ]
    assert not divergences, f"{label}: " + ", ".join(
        f"{obj!r} vtjson={a} layer={b}" for obj, a, b in divergences
    )


# A non-string key is a clause when it is a *schema* and a declared key when it
# is a *constant*. vtjson splits them that way, and only the second is required
# to be present.
KEY_KINDS: list[tuple[str, Callable[[Any], object], list[object]]] = [
    ("float key", lambda m: {1.5: str}, [{}, {1.5: "x"}, {1.5: 1}, {"a": "x"}]),  # noqa: ARG005
    ("int key", lambda m: {1: str}, [{}, {1: "x"}, {1: 1}, {"a": "x"}]),  # noqa: ARG005
    ("bool key", lambda m: {True: str}, [{}, {True: "x"}, {True: 1}]),  # noqa: ARG005
    ("none key", lambda m: {None: str}, [{}, {None: "x"}, {None: 1}]),  # noqa: ARG005
    ("tuple key", lambda m: {(1, 2): str}, [{}, {(1, 2): "x"}]),  # noqa: ARG005
    ("type key", lambda m: {str: int}, [{}, {"a": 1}, {"a": "x"}]),  # noqa: ARG005
    ("int type key", lambda m: {int: str}, [{}, {1: "x"}, {1: 1}]),  # noqa: ARG005
    (
        "constant and named",
        lambda m: {1: str, "a": int},  # noqa: ARG005
        [{}, {1: "x"}, {"a": 1}, {1: "x", "a": 1}, {1: 1, "a": 1}],
    ),
    (
        "constant and catch-all",
        lambda m: {1: str, str: int},  # noqa: ARG005
        [{}, {1: "x"}, {1: "x", "b": 2}, {1: "x", "b": "z"}],
    ),
    # A construct written as a key is a schema, so it claims the keys it
    # matches. Reading it as a constant instead would declare a key the mapping
    # must carry, and the empty mapping would stop belonging.
    (
        "construct key",
        lambda m: {m.union(str, int): int},
        [{}, {"a": 1}, {1: 1}, {"a": "x"}],
    ),
    (
        "regex key",
        lambda m: {m.regex("[a-z]+"): int},
        [{}, {"ab": 1}, {"AB": 1}, {"ab": "x"}],
    ),
    (
        "construct key beside a named field",
        lambda m: {"a": int, m.union(str, int): str},
        [{}, {"a": 1}, {"a": 1, "b": "x"}, {"a": 1, "b": 2}],
    ),
]


@pytest.mark.parametrize(
    ("label", "build", "objects"), KEY_KINDS, ids=[k[0] for k in KEY_KINDS]
)
def test_a_constant_key_is_declared_and_a_schema_key_is_a_clause(
    label: str,
    build: Callable[[Any], object],
    objects: list[object],
) -> None:
    """A constant key must be present; a schema key only constrains what matches."""
    reference, layer = build(vt), build(vg)
    divergences = [
        (obj, _decide(vt, reference, obj), _decide(vg, layer, obj))
        for obj in objects
        if _decide(vt, reference, obj) != _decide(vg, layer, obj)
    ]
    assert not divergences, f"{label}: " + ", ".join(
        f"{obj!r} vtjson={a} layer={b}" for obj, a, b in divergences
    )


# A float that is the key is looked up, and one a key schema holds is a tolerance.
NEAR = 1.5 + 1e-10
FLOAT_KEYS: list[tuple[str, Callable[[Any], object]]] = [
    ("the key", lambda _m: 1.5),
    ("optional_key", lambda m: m.optional_key(1.5)),
    ("metadata", lambda _m: Annotated[object, 1.5]),
    ("a NewType", lambda _m: NewType("_N", 1.5)),  # ty: ignore[invalid-newtype]
    ("a typing union", lambda _m: Annotated[object, 1.5] | None),
    ("a tuple", lambda _m: (1.5,)),
    ("union", lambda m: m.union(1.5, "x")),
    ("close_to", lambda m: m.close_to(1.5)),
]


@pytest.mark.parametrize(
    ("label", "build"), FLOAT_KEYS, ids=[row[0] for row in FLOAT_KEYS]
)
def test_a_float_is_exact_as_a_key_and_near_inside_one(
    label: str, build: Callable[[Any], object]
) -> None:
    """Each key reaches the verdict vtjson gives it."""
    divergences = [
        (key, a, b)
        for key in (1.5, NEAR, 2.5, (1.5,), (NEAR,), "x", None)
        if (a := _decide(vt, {build(vt): int}, {key: 1}))
        != (b := _decide(vg, {build(vg): int}, {key: 1}))
    ]
    assert not divergences, f"{label}: " + ", ".join(
        f"{key!r} vtjson={a} layer={b}" for key, a, b in divergences
    )


# Each dict schema whose keys valgebra's literal cannot all spell, so its clauses run
# beside the mapping: the clauses alone, beside a field, and beside a field one claims.
BESIDE: list[tuple[str, Callable[[Any], object]]] = [
    ("one clause", lambda m: {m.regex("a.*"): int}),
    ("a clause of no value", lambda m: {m.regex("a.*"): m.nothing()}),
    ("the start of a key", lambda m: {m.regex("a", fullmatch=False): int}),
    (
        "the start of a key, beside a field",
        lambda m: {m.regex("a", fullmatch=False): int, "name": str},
    ),
    ("two clauses", lambda m: {m.regex("a.*"): int, m.regex(".*b"): str}),
    ("a clause and a type", lambda m: {m.regex("a.*"): int, bytes: str}),
    ("beside a field", lambda m: {m.regex("a.*"): int, "name": str}),
    ("beside an optional field", lambda m: {m.regex("a.*"): int, "name?": str}),
    ("beside a field it claims", lambda m: {m.regex("a.*"): int, "ab": str}),
    ("beside a required `?`", lambda m: {m.regex("a.*"): int, "ab\\?": str}),
    ("beside a constant", lambda m: {m.regex("a.*"): int, 1: str}),
    ("by an order bound", lambda m: {m.ge(5): int}),
    ("by an order bound, beside a field", lambda m: {m.ge(5): int, "name?": str}),
]


class _Text(str):
    """A string of a class of its own, which `re` reads as the text it holds."""

    __slots__ = ()


_WRITTEN: list[object] = [1, "x", None]
BESIDE_OBJECTS: list[object] = [
    {},
    None,
    ["a"],
    *(
        {key: value}
        for key in (
            *("a", "ab", "b", "ab?", 1, 7, b"a"),
            *(_Text("ab"), _Text("b"), _Text("name")),
        )
        for value in _WRITTEN
    ),
    *({"name": value, "a": other} for value in _WRITTEN for other in _WRITTEN),
    *({"ab": value, "a": other} for value in _WRITTEN for other in _WRITTEN),
    *({1: value, "a": other} for value in _WRITTEN for other in _WRITTEN),
    {"name": "x", "zz": 1},
    {"a": 1, "zz": 1},
]


@pytest.mark.parametrize(
    "wrap",
    [
        lambda _m, schema: schema,
        lambda m, schema: m.lax(schema),
        lambda m, schema: m.complement(schema),
        lambda m, schema: m.complement(m.lax(schema)),
    ],
    ids=["strict", "lax", "complement", "complement of lax"],
)
@pytest.mark.parametrize(("label", "build"), BESIDE, ids=[row[0] for row in BESIDE])
def test_a_clause_run_beside_the_mapping_decides_as_vtjson_does(
    label: str,
    build: Callable[[Any], object],
    wrap: Callable[[Any, object], object],
) -> None:
    """Each object reaches the verdict vtjson gives it, in either mode."""
    reference, layer = wrap(vt, build(vt)), wrap(vg, build(vg))
    divergences = [
        (obj, a, b)
        for obj in BESIDE_OBJECTS
        if (a := _decide(vt, reference, obj)) != (b := _decide(vg, layer, obj))
    ]
    assert not divergences, f"{label}: " + ", ".join(
        f"{obj!r} vtjson={a} layer={b}" for obj, a, b in divergences
    )
