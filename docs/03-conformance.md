# vtjson conformance

`vtjson_compat` reads vtjson-style schemas and validates them through valgebra,
reaching the same accept/reject decision as vtjson. This document is the record
of that conformance: the construct-by-construct mapping, and a ledger of the few
places where valgebra intentionally decides differently. Pointing an existing
vtjson schema at valgebra is mostly an import change, plus the differences below.

> This layer is a supported, tested way to run vtjson schemas on valgebra, for as
> long as you need it. For *new* schemas, valgebra's native API — typing
> annotations, the `union`/`intersect`/`complement` algebra, and the `recursive`
> fixpoint — is usually the more direct expression.

## The import change

Replace the vtjson import with the compatibility layer:

```python
import vtjson_compat as vtjson

schema = {"name": str, "age?": int}
vtjson.validate(schema, {"name": "Ada", "age": 36})  # passes
```

The compatibility surface mirrors vtjson's names. Every name on vtjson's
public surface is classified in `tests/test_parity_inventory.py` as supported,
ledgered here as an intentional difference, or not a schema construct at all —
and the three sets must cover that surface exactly, so a vtjson release adding
a construct fails the suite until someone classifies it. Read that file for the
roll-call; a second copy in this page could only drift away from it.

A container class that is not a builtin — a `UserDict`, a `Counter`, a
`UserList`, a `deque` — is still a container schema: it is read for its shape
and admits only its own class, as in vtjson. Text is excluded, because a string
is a sequence of strings and reading one that way descends forever.

A container schema carries the class it is written in: an `OrderedDict` schema
admits no plain `dict`, and a named tuple schema admits no plain tuple, as in
vtjson. A `frozenset` schema is uninhabited for the same reason it is in vtjson
— the set shape wants a `set` and the class wants a `frozenset`.

The construct signatures are vtjson's, argument names included, so a call
written by keyword ports unchanged. `cond` takes cases and nothing else: a
default clause is a trailing `(anything, then)` case, as in vtjson.

## Optional extras

Some validators reuse the same third-party packages vtjson uses. They are not
valgebra runtime dependencies; select the extra that you need when installing
from the Git repository:

- `[formats]` — `email` and `domain_name` (`email-validator`, `idna`,
  `dnspython`).
- `[magic]` — `magic` (`python-magic`, which needs the system libmagic
  library).

Calling one of these validators without its extra installed raises a clear
`ImportError` that names the extra. vtjson installs these heavy dependencies
unconditionally; valgebra makes them opt-in.

## Differences ledger

Every intentional difference, with its note. Almost all concern types, errors,
dependencies, and a few unsupported forms and do **not** change the accept/reject
decision. The exceptions are flagged **decision** below: valgebra follows the
typing spec's model of literals, it reads a value only so deep, and it reads a
cycle entered at two places, where vtjson loses its way back.

| Area | vtjson | valgebra compat | Migration note |
| --- | --- | --- | --- |
| **Literal / constant equality (decision)** | a constant matches by Python `==`, so `1` also accepts `True` and `1.0` (and `0` accepts `False`) | a constant is a *typed singleton*: a value must have the same type and be equal, so `1` rejects `True`/`1.0`. A **float** constant carries vtjson's tolerance within that type, so `1.5` admits any float `math.isclose` calls close to it and no `int` at all. A type variable, a `ParamSpec` and its `args` and `kwargs`, a `TypeVarTuple` and a forward reference are no literal valgebra holds, and each matches by vtjson's own `!=`, type unasked | valgebra follows the typing spec, which treats `Literal[1]`, `Literal[True]`, and `Literal[1.0]` as distinct singletons. If you relied on the cross-type match, widen the schema explicitly (e.g. `union(1, True)`). |
| Malformed schema | raises `vtjson.SchemaError` when a construct's arguments cannot express a set of values | raises `vtjson_compat.SchemaError`, a different class with the same role | Catch `vtjson_compat.SchemaError`. Both refuse the schema at construction, so a bound nothing can be ordered against, or a pattern nothing can match, never becomes a validator with a constant verdict. |
| Error type | raises `vtjson.ValidationError` | raises `valgebra` `ValidationError` (a different class, with structured `code`/`path`/`expected`/`value`) | Catch `vtjson_compat.ValidationError`. `is_valid`-style checks never raise. |
| Error report | one first-failure string, at the first place its walk meets: a record's wrong value in the value's key order, a missing key in the order a `set` of the keys hands them over, which moves with the hash seed | one structured violation, the first of valgebra's report: a record's failures come by field name, whatever order the schema declares its keys in and the value holds them in, a missing key in its name's place, and the walk stops at the failure it reports. The message opens with the name the call was given and the path as vtjson spells them, `request['worker_info']['worker_arch']`, before valgebra's expectation. Where the failure is of a mapping's key and not of the value under it, which vtjson tells as `request['a'] is not in the schema`, the place is `request['a'], key`, and the item of `err.errors` holds `"part": "key"`, as it does for an undeclared key, which the expectation names. The expectation names a failed check by the name vtjson's message gives its schema, `a passing div(3,remainder=1)` or a rule's own name; `code`, `path`, `expected` and `value` are valgebra's | Read `err.code`/`err.path` instead of parsing a message. A value wrong at two keys is told of the one first by name, which need not be the one vtjson names. |
| How often a check runs | a check runs each time the walk reaches it, in the order the schema is written: a union asks its arms and `intersect` its members first to last and stops at the first that settles the value, so `union(check, int)` runs the check on `5`, and `intersect(check, int)` runs it on `"x"` and names it in the refusal | a check runs where valgebra's walk reaches it. A union and a meet ask a member that runs Python on the value after every member that runs none, so a check beside a kind or a bound runs only on a value they leave unsettled, and on `5` and `"x"` not at all. Elsewhere the order is valgebra's: `regex` runs Python's `re`, so `intersect(regex("a+"), check)` runs the check on `2`, and `union([check, ...], [int, ...])` asks the list of ints first and runs it on no item of `[2, 4]`. `validate` and `safe_cast` decide a refused value before they explain it, so a check the value reaches may run twice: `{"k": check}` runs it twice on `{"k": 3}`, where `is_valid` runs it once. A union tells what its checks of the value itself answered as it asked them, so `union(check, div(3))` runs it once on any value it refuses. A call keeps what a recursive schema answers of a value, so `is_valid` runs a check inside one at most twice at each place of the value, however many arms of a union read that place, where vtjson runs it at each reading | Keep a check free of side effects: both reach one decision from its answer, not from how often or in what order it is asked. A refusal names the first member valgebra finds refusing, so `intersect(check, int)` refuses `"x"` as no `int` where vtjson names the check. The order is valgebra's, which asks Python last so that a value a set settles costs no call. |
| A refused conditional | `ifthen` and `cond` ask the condition, then name what the branch it picks refuses: `ifthen(is_big, {"kind": "a", "v": int}, {"kind": "b", "v": int})` refuses `{"kind": "a", "v": 1}`, which `is_big` does not admit, at `object['kind']` | a conditional is the union of its branches, each met with its condition or the condition's complement. Where the branches are records told apart by a constant, valgebra explains a refused value against the branch its constant names, whichever the condition picks: that value is told `object: expected a passing is_big`, and `{"kind": "a", "v": "x"}` is told of `object['v']` | Read the refusal as why the value is not the branch its constant names. The decision is vtjson's. Written as two implications met, the conditional would ask its condition of a value neither branch admits, which the union refuses without a call. |
| A refused union of records | `union` names what each arm refuses, first to last, joined by `and`: `union({"kind": "a", "v": int}, {"kind": "b", "w": int})` refuses `{"kind": "c", "v": 1}` as `object['kind'] (value:'c') is not equal to 'a' and object['w'] is missing` | where a constant tells the arms apart, one failure: at the constant where no arm holds the value's, `object['kind']: expected one of: the literal 'a', the literal 'b'`, with the code `union_error`, and at the field refused in the one arm that holds it. An `intersect` of a record and a check is told apart as its record is | Read `err.path` for the place: it is the constant's key where the value names no arm. The decision is vtjson's. |
| `float` | also admits `int` | mapped to `union(int, float)`, so the decision matches | None — parity holds. valgebra's own `float` is floats-only, equal to vtjson's `float_`. |
| A named schema in a refusal | `set_name(schema, name)` names a refusal by the name, `is not of type 'valid_worker_arch'` | the name is ignored, and the message names the set valgebra reads: a union of literals names every member, so fishtest's refusal of an unknown `worker_arch` lists each architecture it admits | Read `err.code`/`err.path` rather than the message. valgebra has no label a validator carries into its expectation, which is valgebra's to add, not this layer's to imitate. |
| Labeled recursion | `set_label` + validate-time `subs` | not supported; `set_name`/`set_label` are accepted but their labels are ignored | Express recursion by self-reference, which is supported, or with valgebra's `recursive` fixpoint. |
| `magic` | always available (libmagic installed) | needs the `valgebra-vtjson[magic]` extra | Install the extra, or replace with a predicate. |
| `email`, `domain_name` | always available | need the `valgebra-vtjson[formats]` extra | Install the extra. |
| A value that raises under inspection | most constructs let the exception out of `validate`, so a value with a raising `__len__`, `__contains__`, `__eq__` or property crashes the call | the value is rejected, and the violation names the value rather than the predicate that inspected it | Catch `ValidationError`, not the value's own exception. A rejection where vtjson crashes is the one direction this layer does not follow it. |
| An optional attribute the value lacks | `fields`, and `protocol` reading a `NotRequired` hint, read it anyway, and `validate` raises `AttributeError` | the value is rejected, so an optional attribute decides as a required one does | Supply the attribute, or catch `ValidationError`. vtjson admits no value lacking it, and neither does the layer. |
| Your own raising `__validate__` hook | the exception leaves `validate` | the value is rejected, with `predicate_error` | Catch `ValidationError`, and read `err.code`: `predicate_error` means the hook you supplied raised, which is a bug in the hook rather than a property of the value. A callable schema that raises is a failure in both, as vtjson reads it, so its `complement` admits the value. |
| A length of the value's own | `size` and a fixed-length sequence call `len(obj)`, so a `str` or `list` subclass is measured by the `__len__` it writes, and a raising one crashes the call | the walk measures what a value of a builtin's subclass holds, and calls no `__len__` the subclass writes | None for ordinary values. One that lies about its length is judged on what it holds: `size(1, 3)` refuses six characters whose `__len__` answers 2, where vtjson admits them. |
| `make_type`'s `subs` | performs the substitution | accepts the argument and raises `NotImplementedError` when it is non-empty | Express recursion with valgebra's `recursive` fixpoint. Ignoring the argument would build a type over a schema the caller did not ask for. |
| Schema nesting depth and size | unbounded short of Python's own recursion | a schema reaching 128 levels of valgebra nesting, or 100,000 of its nodes, is refused with a `ValueError` when it is built. A one-element list costs two levels, so `[[[…]]]` is refused at 64. `ifthen` with an else-branch holds its condition twice, once for each branch, so one nested in its own condition doubles at each level and, around an `int`, is refused at 15 | Flatten the schema, or express the repetition with a homogeneous `[T, ...]`, which costs one level and so is refused at 128. An `ifthen` with no else-branch holds its condition once. |
| **Value nesting depth (decision)** | a value is read to its last level, until Python's recursion limit gives out — a few hundred levels, by interpreter and shape — and past it `validate` raises `RecursionError` | against a recursive schema valgebra reads a value to 128 levels of recursion, so a value nested 128 levels or deeper is rejected with `recursion_limit`, and so is it by the schema's `complement`, since the walk stopped there rather than decided | A document nested that deep is refused where vtjson admits it. The bound is valgebra's, sized so its walk fits a 1 MiB thread stack, and nothing in the layer lifts it. |
| **A cycle entered at two places (decision)** | a schema naming two containers of one cycle, `{"a": n, "b": u}` where `u = [n]` and `n["n?"] = u`, refuses a value nested back through the first, with a message holding a `KeyError` of its own: compiling the second drops what the first reads to return | both places are the one fixpoint, so the value is admitted | None for a schema entering its cycle once. Where both libraries must agree, build the cycle twice. |
| **A key that is no text and equals a field's name (decision)** | a mapping is asked for the name, so a key whose `__eq__` and `__hash__` answer for the string `"name"` is that field, and each clause is asked of the key itself: `{"name": str, str: int}` refuses `{key: 1}` | valgebra finds the same field, and which clauses claim it is settled by the name when the schema is built, so that schema admits `{key: 1}`. Where Python is asked of the keys, as under a `regex`, a strict mapping refuses such a key at a name the clause claims | Key a mapping with the text itself. A name no clause claims is read alike by both. |
| A `__validate__` hook | called with `name` naming the value's place, `object['k']` or `object[3]`, by keyword in most places and positionally under a sequence; an answer that is not a string is a failure where it is compared and crashes the call where it is joined into a message, under a record's field or a union's arm | called by keyword with `name="object"` wherever it sits, and an answer that is not the empty string rejects the value everywhere | Take the four parameters vtjson documents, `obj, name, strict, subs`, and answer `""` for a pass and a message for a failure. A hook that decides by its `name`, or that takes its parameters only one way, decides differently: the layer validates through valgebra, which does not tell a predicate where its value sits. |
| A construct's class | each construct is a class, so `isinstance(s, ge)` and `class mine(ge)` can be written, and an instance carries a `__name__` | each is a function giving an instance of `compiled_schema` or `wrapper`, so the first two raise `TypeError`, and `make_type` over one names its type `schema` | Derive from `compiled_schema` or `wrapper`, which are vtjson's, and name a made type where the name matters. |
| A bound whose `==` raises | the construct reads it when it builds, and lets the exception out | the bound's order alone is read, so the schema builds and decides | None for an ordinary bound. A rejection or a verdict where vtjson crashes is the direction this ledger already records. |
| A value with an order of its own | `ge(1)` asks `1 <= value`, and Python asks the value first where its class derives from the bound's, or where the bound cannot order it, as an `int` cannot a `float` | the walk compares what a value of a builtin's subclass holds, and asks no comparison the subclass writes | An ordinary value answers both alike. An `int` ordered the other way round is compared as the integer it holds: a 2 is admitted by `ge(1)`, where vtjson refuses it. |
| `make_type`'s `debug` | prints each failure's message | accepted, and prints nothing | Call `validate` where the message is wanted. |
| `Apply` / `skip_first` | reorder how `Annotated` arguments apply | not supported (the layer applies `Annotated` metadata in declaration order) | Reorder the `Annotated` arguments instead; valgebra has no apply-order modifier. |

Strictness settles only what happens to a key or a position the schema does
**not** declare: `strict` rejects it, `lax` admits it. A fixed-length sequence
declares positions the way a record declares keys, so a lax `[int, str]` checks
those two and admits whatever follows them, and a `TypedDict` declares keys the
same way. A class that declares nothing — an instance check, an enum — has no
undeclared member for laxness to free. A record's named fields and its typed catch-all are
clauses either way, so neither mode discards them. Laxness stops at a set, as in
vtjson, which validates every member strictly: a lax `{(int,)}` refuses
`{(1, 2)}`. Nesting follows vtjson too —
each wrapper settles its own mode, and an enclosing wrapper cannot reach inside
one, so the innermost mode stands.

A schema that contains itself is a recursive schema, as in vtjson: a dict whose
field holds the dict, or two that reach each other, denote the least set closed
under their shape. Least means a shape reachable only through infinite nesting
has no finite member, so a list schema that is its own only element admits
nothing. Strictness reaches a recursive record like any other.

Strictness reaches the record a combinator carries: `lax(union({"a": int},
str))` frees the record's undeclared keys, as it does in vtjson, and so do
`intersect`, `ifthen`, `cond`, `complement`, `filter`, `set_name` and `protocol`.
`set_label` is the exception, and it is vtjson's: a labeled schema is validated
strictly whatever the ambient flag says, so neither an enclosing `lax` nor
`validate(strict=False)` reaches inside it.

`Annotated[T, *rest]` is `T` and every one of `rest`, each read as a schema in
its own right, as vtjson reads it — so a construct written in the metadata
constrains the value rather than decorating it, including inside a subscripted
generic such as `dict[str, Annotated[int, ge(0)]]`.

A subscripted generic is read by what its origin is, not by whether that origin
is a builtin. A `Mapping` subclass gives a mapping over the two arguments and a
`Container` subclass a collection over the one, and the value must be an
instance of the origin as well — so `Sequence[int]`, `Mapping[str, int]`,
`deque[int]` and `OrderedDict[str, int]` all decide as they do in vtjson, and
the wrong number of arguments, on a builtin origin as on any other, is a
`SchemaError` rather than a verdict. An
origin that names neither kind falls back on vtjson's own rule for a schema it
cannot place, which reads the form as an instance check if it answers to `type`,
calls it if it is callable, and compares it otherwise: `P.args` admits the
`args` of that `P` and nothing else. `type[int]` is called, and `type(value)`
answers a class, so it admits everything.

A class written as a schema is read by what kind of class it is. A `TypedDict`,
a `Protocol` and a `NamedTuple` are **structural**: the type hints the class
declares are checked against the value's items or attributes, and the value's
own class is never consulted. So two `NamedTuple`s declaring the same field are
the same schema, a wider value satisfies a narrower schema, and a `NamedTuple`
schema additionally demands a tuple. `runtime_checkable` does not enter into it
— it governs `isinstance`, which asks only whether an attribute is present,
where the schema also enforces its declared type. Every other class — a
dataclass, an enum, a plain class — is an instance check.

A field is required as vtjson's `protocol` reads it, which is not always what
the class's `__required_keys__` says. The class's own `total` decides every
field it has, inherited ones included, and a `typing.Required` or
`typing.NotRequired` at the top of a hint overrides it. A qualifier further in,
`ReadOnly`, and one from `typing_extensions` on a release whose `typing` lacks
it, is not read for presence. vtjson calls it as the field's schema, the call
raises, and the field admits nothing, which is what a qualifier written
anywhere else admits too. `Annotated` metadata on a hint constrains the field,
for `protocol` and every structural kind alike.

A class that declares no hints constrains nothing, so it admits every value.
That holds for a bare `collections.namedtuple` used as a schema, which therefore
admits every tuple, and for `protocol` applied to such a class. Only a class
carrying no annotations at all is refused, with a `SchemaError`.

A dict key that is not a string is a **clause** when it is a schema and a
**declared key** when it is a constant: `{int: str}` says nothing about a
mapping with no int key, and `{1: str}` says the mapping carries a `1`.

A key says it is optional as it does in vtjson, in a dict schema and in the
names `fields` takes: a trailing `?`, or `optional_key(key)` for a key of any
type. `"a\?"` is the required key `a?`, and so is `optional_key("a?",
_optional=False)`. `optional_key` is vtjson's class rather than a string
spelling, so it marks a constant of any type: `{optional_key(1): str}` admits a
mapping with no `1`.

A dict key that more than one clause claims — a named field whose own
catch-all also matches its name — belongs when **any** of those clauses admits
the value, as in vtjson. Which catch-alls claim a literal key is settled when
the schema is built, so the check costs nothing per value.

The prefix-plus-repeated-tail list `[A, B, ...]`, the matching tuple shapes
(`(T, ...)` and `(A, B, ...)`), multi-element sets (`{A, B}`, where every member
matches `A` or `B`), and heterogeneous mappings (several key-schema →
value-schema clauses, or a named key mixed with a key-schema catch-all, e.g.
`{str: int, int: str}` or `{"name": str, str: int}`) all translate with exact
parity: valgebra's sequence-regex node carries the list and tuple shapes, and
its keyed-default mapping node carries the rest.

## Conformance against fishtest

The compatibility layer is checked against the real
[fishtest](https://github.com/official-stockfish/fishtest) schemas, which are
fetched at a pinned commit and run through both vtjson and the compatibility
layer. The pin is the last commit whose `schemas.py` is written in vtjson: from
the next, fishtest states its documents in valgebra, and a file with no vtjson
schema holds nothing for the two engines to compare. Where fishtest's master
holds another `schemas.py` written in vtjson than the pin, a test warns, never
fails, and names the commit that last touched the file, the one to read and pin
next. Every string-keyed schema — including the full run document
(`runs_schema`), `api_schema`, every variant of `action_schema`, and
`results_schema` — is seeded with documents written for the test, which both
accept, and every mutation of a seed reaches vtjson's decision: a key added or
deleted, a value replaced by one of another kind, an int and a float swapped,
NaN and infinity. The two that part are the typed-singleton row above: a
finished run writes `0.0` for `nps` and `games_per_minute`, which vtjson's `==`
meets with the int `0` and valgebra does not. All six schema-keyed tables reach
identical decisions too: `cache_schema`, `wtt_map_schema`, `connections_counter_schema`,
`books_schema`, the `unfinished_runs_schema` set, and `worker_runs_schema` —
whose value is a *mixed* record-plus-catch-all (`{run_id: True, "last_run":
run_id}`) that valgebra's keyed-default mapping expresses. fishtest's own
`magic`, `ObjectId`, and `set_label`/`subs` usages map to the optional extras, an
`isinstance` check, and `recursive` respectively. **Every fishtest schema conforms;
no schema is unsupported.**

## A worked example

```python
import vtjson_compat as vtjson


def is_valid(schema: object, obj: object) -> bool:
    try:
        vtjson.validate(schema, obj)
    except vtjson.ValidationError:
        return False
    return True


run = {
    "id": vtjson.regex(r"[0-9a-f]{24}"),
    "games": vtjson.intersect(int, vtjson.ge(0)),
    "state": vtjson.union("pending", "active", "finished"),
    "config": vtjson.lax({"priority?": int}),  # extra keys allowed
}

ok = {
    "id": "0123456789abcdef01234567",
    "games": 10,
    "state": "active",
    "config": {"priority": 1, "note": "extra ok"},
}
assert is_valid(run, ok)

bad = {"id": "nope", "games": -1, "state": "paused", "config": {}}
assert not is_valid(run, bad)
```
