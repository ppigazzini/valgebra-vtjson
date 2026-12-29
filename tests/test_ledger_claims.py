"""The ledger's checkable claims, checked.

A differences ledger is prose a reader is asked to trust, and most of its rows
are about intent. Some are measurements — how deep a schema may nest, and what a
recommended shape costs — and a measurement in prose that nothing re-runs is a
number that was true once.

These pin the depth rows: how deep a schema may nest, and how deep a value is
read against a recursive one. Each limit belongs to valgebra rather than to this
layer, so a valgebra release can move it; that is the point of measuring here
rather than quoting.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import vtjson as vt

import vtjson_compat as vg

if TYPE_CHECKING:
    from collections.abc import Callable

_LEDGER = (
    Path(__file__).resolve().parent.parent / "docs" / "03-conformance.md"
).read_text(encoding="utf-8")

# Far past any bound, so a shape that never refuses fails rather than hangs.
_CEILING = 300


def _first_refused_depth(wrap: Callable[[Any], Any]) -> int:
    """Return the nesting depth at which the translator first refuses ``wrap``."""
    schema: Any = int
    for depth in range(1, _CEILING):
        schema = wrap(schema)
        try:
            vg.compile(schema)
        except Exception:  # noqa: BLE001  (any refusal is the bound being hit)
            return depth
    pytest.fail(f"no depth below {_CEILING} was refused")
    return _CEILING  # pragma: no cover - pytest.fail does not return


# Each shape, beside the words the ledger gives the depth it is refused at.
SHAPES: list[tuple[str, Callable[[Any], Any], str]] = [
    ("a one-element list", lambda inner: [inner], "so `[[[…]]]` is refused at {}. "),
    (
        "a homogeneous list",
        lambda inner: [inner, ...],
        "costs one level and so is refused at {}. ",
    ),
    (
        "an ifthen in its own condition",
        lambda inner: vg.ifthen(inner, int, str),
        "doubles at each level and, around an `int`, is refused at {} |",
    ),
]


@pytest.mark.parametrize(("label", "wrap", "told"), SHAPES, ids=[s[0] for s in SHAPES])
def test_the_ledger_names_the_depth_each_shape_reaches(
    label: str, wrap: Callable[[Any], Any], told: str
) -> None:
    """A shape the ledger recommends is one whose cost it states."""
    depth = _first_refused_depth(wrap)
    row = next(
        line for line in _LEDGER.splitlines() if "| Schema nesting depth" in line
    )
    assert told.format(depth) in row, (
        f"{label} is refused at {depth} levels and docs/03-conformance.md does "
        f"not say so; a reader choosing between shapes needs each number"
    )


def test_the_recommended_shape_is_the_deeper_one() -> None:
    """The migration note is only advice if the shape it names goes deeper."""
    assert _first_refused_depth(lambda inner: [inner, ...]) > _first_refused_depth(
        lambda inner: [inner]
    )


def _holding_itself(m: Any) -> object:
    """Return a record whose optional field is the record itself."""
    del m
    node: dict[object, object] = {}
    node["n?"] = node
    return node


def _records(depth: int) -> object:
    value: dict[str, object] = {}
    for _ in range(depth):
        value = {"n": value}
    return value


def _listing_itself(m: Any) -> object:
    """Return a list whose elements are an int or the list itself."""
    node: list[object] = []
    node.extend([m.union(int, node), ...])
    return node


def _lists(depth: int) -> object:
    value: object = 1
    for _ in range(depth):
        value = [value]
    return value


VALUE_SHAPES: list[tuple[str, Callable[[Any], object], Callable[[int], object]]] = [
    ("a record holding itself", _holding_itself, _records),
    ("a list of itself in a union", _listing_itself, _lists),
]


def _first_refused_value(schema: object, nest: Callable[[int], object]) -> int:
    """Return the depth at which the layer first refuses a value ``nest`` builds."""
    validator = vg.compile(schema)
    for depth in range(1, _CEILING):
        if not validator.is_valid(nest(depth)):
            return depth
    pytest.fail(f"no value nested below {_CEILING} was refused")
    return _CEILING  # pragma: no cover - pytest.fail does not return


@pytest.mark.parametrize(
    ("label", "schema", "nest"), VALUE_SHAPES, ids=[s[0] for s in VALUE_SHAPES]
)
def test_the_ledger_names_the_depth_a_value_is_read_to(
    label: str, schema: Callable[[Any], object], nest: Callable[[int], object]
) -> None:
    """The row is a decision: vtjson admits the value the layer refuses there."""
    depth = _first_refused_value(schema(vg), nest)
    row = next(
        (line for line in _LEDGER.splitlines() if "Value nesting depth" in line), ""
    )
    assert f"nested {depth} levels" in row, (
        f"{label}: a value nested {depth} levels is refused and the value depth "
        f"row of docs/03-conformance.md does not say so"
    )
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(schema(vg), nest(depth))
    assert refused.value.code == "recursion_limit"
    vt.validate(schema(vt), nest(depth))


@pytest.mark.parametrize("first", ["a", "b"])
def test_a_cycle_entered_at_two_places_is_one_fixpoint(first: str) -> None:
    """The cycle row is a decision: vtjson refuses a value nested through the first."""

    def schema() -> dict[str, object]:
        record: dict[str, object] = {}
        items = [record]
        record["n?"] = items
        entered = {"a": record, "b": items}
        return {key: entered[key] for key in sorted(entered, key=lambda k: k != first)}

    value = {"a": {"n": [{}]}, "b": [{"n": [{}]}]}
    vg.validate(schema(), value)
    with pytest.raises(vt.ValidationError):
        vt.validate(schema(), value)
    assert "| **A cycle entered at two places (decision)** |" in _LEDGER


def test_a_refusal_reports_one_failure_as_vtjson_does() -> None:
    """The error report row: a value wrong in four places is refused by one.

    vtjson's report is the first failure its walk meets. The layer's is the
    first of valgebra's report, so a call that refuses pays for that one, and a
    caller reading `err.errors` reads one violation however many the value has.
    """
    schema = {"a": int, "b": int, "c": [str, ...]}
    value = {"a": "x", "b": "y", "c": [1, 2]}
    with pytest.raises(vt.ValidationError):
        vt.validate(schema, value)
    with pytest.raises(vg.ValidationError) as validated:
        vg.validate(schema, value)
    with pytest.raises(vg.ValidationError) as cast:
        vg.safe_cast(schema, value)
    assert len(validated.value.errors) == len(cast.value.errors) == 1
    assert validated.value.path == cast.value.path == ("a",)
    explanation = vg.compile(schema).__validate__(value, "object", True, {})
    assert explanation == str(validated.value)
    row = next(line for line in _LEDGER.splitlines() if "| Error report |" in line)
    assert "one structured violation" in row


@pytest.mark.parametrize(
    ("schema", "value", "place", "path"),
    [
        (int, "x", "request", ()),
        ({"worker_info": {"worker_arch": str}}, {"worker_info": {"worker_arch": 1}},
         "request['worker_info']['worker_arch']", ("worker_info", "worker_arch")),
        ([int, ...], [1, "x"], "request[1]", (1,)),
        ({str: int}, {"k": "x"}, "request['k']", ("k",)),
    ],
    ids=["at the root", "under a record", "under a list", "under a mapping"],
)  # fmt: skip
def test_a_refusal_names_its_place_as_vtjson_does(
    schema: object, value: object, place: str, path: tuple[object, ...]
) -> None:
    """The error report row: the message opens with the name and vtjson's path.

    vtjson names the place a value failed as the name it was given and each key
    and index after it; the layer's message opens with the same place, before
    valgebra's expectation, and the failure's code and path stay valgebra's.
    """
    with pytest.raises(vt.ValidationError) as told:
        vt.validate(schema, value, "request")
    assert str(told.value).startswith(place)
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(schema, value, "request")
    assert str(refused.value).startswith(f"{place}: expected ")
    assert (
        refused.value.message
        == str(refused.value)
        == refused.value.errors[0]["message"]
    )
    assert refused.value.path == path
    explanation = vg.compile(schema).__validate__(value, "request", True, {})
    assert explanation == str(refused.value)
    with pytest.raises(vg.ValidationError) as cast:
        vg.safe_cast(schema, value)
    assert str(cast.value).startswith(f"object{place.removeprefix('request')}: ")


@pytest.mark.parametrize(
    ("schema", "value", "place", "mark"),
    [
        ({int: str}, {"a": "x"}, "run['a']", ", key"),
        ({int: str}, {1: 1}, "run[1]", ""),
        ({"r": {str: int}}, {"r": {3: 1}}, "run['r'][3]", ", key"),
        ({"a": int, int: str}, {"a": 1, "b": 1}, "run['b']", ", key"),
        ({"a": int}, {"a": 1, "b": 2}, "run['b']", ""),
    ],
    ids=["a key", "its value", "under a field", "beside a field", "undeclared"],
)
def test_a_refusal_tells_a_key_from_the_value_under_it(
    schema: object, value: object, place: str, mark: str
) -> None:
    """The error report row: `, key` after the place says the key is refused.

    vtjson says so in words, `run['a'] is not in the schema`, where a wrong value
    is named by its schema. The path of both ends at the key, so without the mark
    `expected int, got 'a'` reads as the value's. An undeclared key needs none,
    since the expectation names the key.
    """
    with pytest.raises(vt.ValidationError) as told:
        vt.validate(schema, value, "run")
    refused_key = str(told.value) == f"{place} is not in the schema"
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(schema, value, "run")
    assert str(refused.value).startswith(f"{place}{mark}: expected ")
    assert (refused.value.errors[0].get("part") == "key") is refused_key
    row = next(line for line in _LEDGER.splitlines() if "| Error report |" in line)
    assert "`request['a'], key`" in row


def _total_games_must_match(run: object) -> bool:
    """Refuse every run: a rule written as fishtest writes its own."""
    del run
    return False


@pytest.mark.parametrize(
    ("make", "value"),
    [
        (lambda _: _total_games_must_match, {"games": 2}),
        (lambda _: lambda _obj: False, 1),
        (lambda m: m.email, "nope"),
        (lambda m: m.regex(r"^a+$"), "b"),
        (lambda m: m.regex(r"^a+$", name="letters"), "b"),
        (lambda m: m.regex(regex="a", fullmatch=False), "b"),
        (lambda m: m.div(3, 1), 3),
        (lambda m: m.div(2, name="even"), 3),
        (lambda m: m.glob("*.py"), "a.txt"),
        (lambda m: m.ip_address(version=4), "::1"),
        (lambda m: m.date_time("%Y"), "x"),
        (lambda m: m.close_to(1.0), 2.0),
        (lambda m: m.one_of("a", "b"), {}),
        (lambda m: m.unique, [1, 1]),
        (lambda _: 1.5, 2.5),
    ],
    ids=[
        "a rule", "a lambda", "a bare construct", "a construct's call",
        "a given name", "by keyword and default", "a default passed",
        "a given name over the call", "a pattern", "a keyword", "a format",
        "a tolerance", "several keys", "a nullary construct", "a float constant",
    ],
)  # fmt: skip
def test_a_refusal_names_its_schema_as_vtjson_does(
    make: Callable[[Any], object], value: object
) -> None:
    """The error report row: a failed check is named by the name vtjson gives it.

    valgebra names a failed predicate by its callable, and the layer's checks
    take the name vtjson's message gives the schema: a caller's callable its
    own, a construct the call that made it or the name it was given. Where
    vtjson's refusal reads `is not of type 'div(3,remainder=1)'`, the layer's
    expects `a passing div(3,remainder=1)`.
    """
    with pytest.raises(vt.ValidationError) as told:
        vt.validate(make(vt), value, "run")
    named = re.search(r"is not of type '(.*?)'(?:: |$)", str(told.value))
    assert named is not None, str(told.value)
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(make(vg), value, "run")
    assert refused.value.errors[0]["expected"] == f"a passing {named.group(1)}"


def _counting() -> tuple[Callable[[object], bool], list[int]]:
    """Return a check admitting an even integer, and the count of its calls."""
    calls = [0]

    def check(value: object) -> bool:
        calls[0] += 1
        return type(value) is int and value % 2 == 0

    return check, calls


@pytest.mark.parametrize(
    ("make", "value", "told", "asked"),
    [
        (lambda m, check: m.union(check, int), 5, 1, (0, 0, 0)),
        (lambda m, check: m.intersect(check, int), "x", 1, (0, 0, 0)),
        (lambda m, check: m.intersect(m.regex("a+"), check), 2, 0, (1, 1, 1)),
        (lambda m, check: m.union([check, ...], [int, ...]), [2, 4], 2, (0, 0, 0)),
        (lambda _, check: {"k": check}, {"k": 3}, 1, (1, 2, 2)),
        (lambda m, check: m.union(check, m.div(3)), "a", 1, (1, 1, 1)),
        (lambda m, check: m.union(check, m.div(3)), {"k": 1}, 1, (1, 1, 1)),
    ],
    ids=[
        "beside a kind", "refused by a kind", "beside a pattern", "on items",
        "explained", "in a union", "in a union, of a dict",
    ],
)  # fmt: skip
def test_a_check_runs_where_valgebras_walk_reaches_it(
    make: Callable[[Any, object], object],
    value: object,
    told: int,
    asked: tuple[int, int, int],
) -> None:
    """The row "How often a check runs": a decision alike, a count apart.

    vtjson runs the check each time it reaches it in the order written; the
    layer runs it where valgebra's walk does, after every member that runs no
    Python, and `validate` and `safe_cast` decide a refused value before they
    explain it, but for a union, which runs a check of the value once for both.
    ``told`` is vtjson's count, and ``asked`` the layer's under `is_valid`,
    `validate` and `safe_cast`.
    """
    check, calls = _counting()
    expected = _accepts_by(lambda: vt.validate(make(vt, check), value))
    assert calls[0] == told
    layer = make(vg, check)
    counted = []
    for decide in (
        lambda: vg.compile(layer).is_valid(value),
        lambda: _accepts_by(lambda: vg.validate(layer, value)),
        lambda: _accepts_by(lambda: vg.safe_cast(layer, value)),
    ):
        calls[0] = 0
        assert decide() is expected
        counted.append(calls[0])
    assert tuple(counted) == asked
    assert "| How often a check runs |" in _LEDGER


@pytest.mark.parametrize(("leaf", "expected"), [(2, True), (3, False)])
def test_a_check_under_a_recursion_runs_by_place(leaf: int, expected: bool) -> None:  # noqa: FBT001
    """The row "How often a check runs": a recursive schema's answer is kept.

    Each record is read by three arms of a union, so vtjson asks the check of the
    innermost one three times as often for each record around it. valgebra keeps
    what the recursive schema answered of a value until the call ends, and a
    refusal walks a value once more, to say why it is refused.
    """
    check, calls = _counting()

    def tree(module: Any) -> Any:
        node: dict[str, object] = {"n": check}
        node["sub?"] = module.union([node, "a"], [node, "b"], [node, "c"])
        return module.compile(node)

    depth = 5
    value: dict[str, object] = {"n": leaf}
    for _ in range(depth):
        value = {"n": 2, "sub": [value, "c"]}
    reference, layer = tree(vt), tree(vg)
    calls[0] = 0
    assert _accepts_by(lambda: vt.validate(reference, value)) is expected
    assert calls[0] == sum(3**level for level in range(depth + 1))
    calls[0] = 0
    assert layer.is_valid(value) is expected
    assert calls[0] <= 2 * (depth + 1)
    calls[0] = 0
    assert _accepts_by(lambda: vg.validate(layer, value)) is expected
    assert calls[0] <= 4 * (depth + 1)
    row = next(line for line in _LEDGER.splitlines() if "| How often a check" in line)
    assert "keeps what a recursive schema answers of a value" in row


class _Named:
    """No text, and equal to the text `name`, by which a dict finds it."""

    def __eq__(self, other: object) -> bool:
        return other == "name"

    def __hash__(self) -> int:
        return hash("name")


@pytest.mark.parametrize(
    ("schema", "value", "reference", "layer"),
    [
        (lambda _: {"name": str, str: int}, 1, False, True),
        (lambda _: {"name": str, str: int}, "x", True, True),
        (lambda m: {"name": str, m.regex("n.*"): int}, 1, False, False),
        (lambda m: {"name": str, m.regex("n.*"): int}, "x", True, False),
        # No clause claims the name, so the field alone decides.
        (lambda _: {"name": str}, "x", True, True),
        (lambda _: {"name": str}, 1, False, False),
        (lambda _: {"name": str, int: int}, "x", True, True),
        (lambda m: {"name": str, m.regex("a.*"): int}, "x", True, True),
        (lambda m: {"name": str, m.regex("a.*"): int}, 1, False, False),
    ],
)
def test_a_key_equal_to_a_name_is_read_by_the_name(
    schema: Any,
    value: object,
    reference: bool,  # noqa: FBT001
    layer: bool,  # noqa: FBT001
) -> None:
    """The row "A key that is no text and equals a field's name"."""
    obj = {_Named(): value}
    assert _accepts_by(lambda: vt.validate(schema(vt), obj)) is reference
    assert _accepts_by(lambda: vg.validate(schema(vg), obj)) is layer
    assert "| **A key that is no text and equals a field's name (decision)** |" in (
        _LEDGER
    )


def test_a_refusal_names_the_member_valgebra_finds_refusing() -> None:
    """The row "How often a check runs": the member a refusal names.

    vtjson asks an intersection's members in the order written and names the
    first that refuses; valgebra asks the kind before the check, so the layer
    names the kind and runs the check no time.
    """
    check, calls = _counting()
    with pytest.raises(vt.ValidationError) as told:
        vt.validate(vt.intersect(check, int), "x")
    assert "is not of type 'check'" in str(told.value)
    calls[0] = 0
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(vg.intersect(check, int), "x")
    assert refused.value.errors[0]["code"] == "int_type"
    assert calls[0] == 0
    row = next(
        line for line in _LEDGER.splitlines() if "| How often a check runs |" in line
    )
    assert 'refuses `"x"` as no `int`' in row


class _ShortText(str):
    """Text answering 2 for its length, whatever it holds."""

    __slots__ = ()

    def __len__(self) -> int:
        return 2


class _ShortList(list[object]):
    """A list answering 2 for its length, whatever it holds."""

    def __len__(self) -> int:
        return 2


@pytest.mark.parametrize("value", [_ShortText("abcdef"), _ShortList([1] * 6)])
def test_a_value_is_measured_by_what_it_holds(value: object) -> None:
    """The row "A length of the value's own": vtjson asks the value's `__len__`."""
    vt.validate(vt.size(1, 3), value)
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(vg.size(1, 3), value)
    assert refused.value.code == "too_long"
    assert "| A length of the value's own |" in _LEDGER


def _is_big(value: object) -> bool:
    """Admit a dict marked big: a condition only Python can ask."""
    return isinstance(value, dict) and value.get("big") is True


def _tagged(tag: str) -> dict[str, object]:
    return {"kind": tag, "big?": bool, "v": int}


@pytest.mark.parametrize(
    ("value", "layer"),
    [
        ({"kind": "a", "v": 1}, "object: expected a passing _is_big, "),
        ({"kind": "a", "v": "x"}, "object['v']: expected int, "),
        ({"kind": "b", "v": "x", "big": True}, "object['v']: expected int, "),
    ],
    ids=["the condition", "a field of the first", "a field of the second"],
)
@pytest.mark.parametrize(
    "make",
    [
        lambda m: m.ifthen(_is_big, _tagged("a"), _tagged("b")),
        lambda m: m.cond((_is_big, _tagged("a")), (m.anything, _tagged("b"))),
    ],
    ids=["ifthen", "cond"],
)
def test_a_refused_conditional_names_the_branch_its_constant_names(
    make: Callable[[Any], object], value: object, layer: str
) -> None:
    """The row "A refused conditional": one decision, told of another branch.

    vtjson asks the condition and names what the branch it picks refuses, here
    the constant. The layer's conditional is a union of records told apart by
    that constant, and valgebra explains a value against the one it names.
    """
    with pytest.raises(vt.ValidationError) as told:
        vt.validate(make(vt), value)
    assert str(told.value).startswith("object['kind'] ")
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(make(vg), value)
    assert str(refused.value).startswith(layer)
    assert "| A refused conditional |" in _LEDGER


@pytest.mark.parametrize(
    ("value", "vtjsons", "layers"),
    [
        (
            {"kind": "c", "v": 1},
            "object['kind'] (value:'c') is not equal to 'a' and object['w'] is missing",
            "object['kind']: expected one of: the literal 'a', the literal 'b', ",
        ),
        (
            {"kind": "a", "v": "x"},
            "object['v'] (value:'x') is not of type 'int' and object['w'] is missing",
            "object['v']: expected int, ",
        ),
    ],
    ids=["no arm's constant", "the first arm's constant"],
)
@pytest.mark.parametrize(
    "first",
    [lambda _, arm: arm, lambda m, arm: m.intersect(arm, m.keys("v"))],
    ids=["a record", "a record met with a check"],
)
def test_a_refused_union_of_records_is_told_at_its_constant(
    first: Callable[[Any, object], object], value: object, vtjsons: str, layers: str
) -> None:
    """The row "A refused union of records": one decision, told once or by arm."""

    def make(m: Any) -> object:
        return m.union(first(m, {"kind": "a", "v": int}), {"kind": "b", "w": int})

    with pytest.raises(vt.ValidationError) as told:
        vt.validate(make(vt), value)
    assert str(told.value).startswith(vtjsons)
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(make(vg), value)
    assert str(refused.value).startswith(layers)
    row = next(
        line
        for line in _LEDGER.splitlines()
        if "| A refused union of records |" in line
    )
    if refused.value.code == "union_error":
        assert vtjsons in row
        assert layers.removesuffix(", ") in row
        assert "`union_error`" in row


def _accepts_by(call: Callable[[], object]) -> bool:
    try:
        call()
    except (vt.ValidationError, vg.ValidationError):
        return False
    return True
