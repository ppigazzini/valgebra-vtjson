# Translation

How a vtjson schema spec becomes a valgebra validator. `_translate` in
`vtjson_compat/_translate.py` owns this; everything here is a claim about that
function and the helpers it calls.

## Classification is a chain, and order is meaning

`_translate` asks a series of questions and the first "yes" wins. The order is
not arbitrary — it mirrors vtjson's own dispatch, and swapping two arms changes
what a schema means.

A schema whose class is a builtin itself, and no subclass of one, is translated by
that class before the series: a scalar type, a plain constant, a `dict`, a `list`, a
`tuple`, a `set`. Not one of the questions can answer for it, since it carries no
hook, no name and no metadata.

The arms, in order: a schema that is already a validator — one built, or a
construct waiting only for a mode — returns itself; an object carrying vtjson's
`__validate__` hook decides by it, called with the strictness in force, ahead
of every reading of a class, as vtjson asks it; `Any`; a `NewType` or a
`typing.TypeAliasType`, read as the schema it names by vtjson's rules rather
than handed to valgebra, which would read that schema by its own; a class; a
container written in a subclass of `dict`, `list`, `tuple` or a set; a container
written in some other class; anything else, which is a leaf.

The arm for a container in some other class stands apart because vtjson dispatches
a container on its abstract kind and only then demands the value be the literal's
own class. `_foreign_kind` answers which builtin it reads as.

## The leaf, and the forms that hide inside it

`_translate_leaf` handles what is not a container. Three things happen there, and
each is a rule vtjson applies that a naive reading misses:

**`Annotated[T, *rest]` is `T` and every one of `rest`, each a schema.** vtjson
reads whatever is written in the metadata as a schema that *constrains* the
value: a construct, and a constant, a mapping, a class or a sequence as well.
valgebra reads the metadata by its own protocol, where a compiled validator, or
a callable that is neither a class nor a typing form, meets the base, and a
constant, a mapping, a class, a typing form or a sequence is metadata it
drops. So the layer translates each item as
a schema, under the base's strictness, and the value meets every one.

**A subscripted generic is a schema, not a callable.** Several are callable, and
calling one builds a container from the value rather than judging it:
`list[int]("a")` is `["a"]`, which a predicate reads as a pass.

**A bare construct is read as vtjson reads its class.** vtjson's constructs are
classes and the layer's are functions, and a function reaches the callable rule
below, which would call it on the value and read the validator it answers as a
pass. vtjson instantiates a bare class deriving from `compiled_schema` when it
compiles one, so a construct whose arguments are all optional is that call, and
one that needs arguments is a `SchemaError`. Any other bare class is an instance
check, which no value here passes, so `union` written bare admits nothing.
`_nullary`, `_needs_arguments` and `_wrapper_class` tag each factory with which
of the three it is.

**A bare callable is a predicate over any value**, which is vtjson's convention.
vtjson binds one argument to its signature when it compiles the schema and
refuses the schema with `SchemaError` where that fails -- a callable needing two
arguments, or none, or one only by keyword -- and `_called` asks the same, in
the leaf and in the generic arm's fallback alike. A plain function answers it
from its code object (`_takes_one`), and anything else through `inspect`, as
vtjson asks. vtjson calls every callable schema, and valgebra does not call a
typing form: it reads `Iterable[int]` or a generic alias in metadata as metadata
it ignores, which admits every value. It also refuses a function written `async
def` or holding a `yield`, whose call returns an object vtjson reads as true, so
in vtjson the schema admits every value. So `_called` hands valgebra a function of
its own that makes vtjson's call. vtjson reads a call that raises as a failure,
and so does that function: let out, the raise stops valgebra's walk, and a stop
is refused by a schema and by its `complement` alike, where vtjson's
`complement` admits the value.

**Anything else is a constant**, as in vtjson, and valgebra holds most of them as
a literal. It refuses the objects the typing runtime builds to name a type
rather than be one: a type variable, a `ParamSpec` and its `args` and `kwargs`,
a `TypeVarTuple`, a forward reference. vtjson reads each as a constant, so the
layer asks the question vtjson asks, `value != schema`, of that one object.
`P.args` reaches this rule from the generic arm below, since its origin is `P`:
read as a predicate, it is metadata valgebra drops, and admits every value.

valgebra also refuses a compiled pattern and a marker of `annotated_types` written
where a schema goes, since each narrows a type inside `Annotated`. vtjson has no
rule for either, so each is the constant it is, and `_constant` writes it as
valgebra spells one, `Literal[m]`: a node, where a predicate would be asked in
Python and would keep a mapping keyed by one out of the walk.

## A class is read by what kind of class it is

Three kinds are **structural** — the hints the class declares, checked against
the value, with the value's own class never consulted:

| kind | recognized by | denotes |
|---|---|---|
| `TypedDict` | `is_typeddict` | a mapping whose items match the hints |
| `Protocol` | `_is_protocol` | an object whose attributes match the hints |
| `NamedTuple` | a `tuple` subclass with `_fields` | a tuple, and those attributes |

Everything else is an instance check, which is what vtjson gives a plain type,
and `instance_of` is that set in valgebra: the class's instances, whatever their
fields hold. `Validator` would read a dataclass as the class met with a record
of its fields, so an instance whose field holds another type, or was never set,
is no member there and is one in vtjson. A class valgebra cannot read at all --
the bare `typing.Union`, which from 3.14 is the class of every union object --
is asked `isinstance` through a predicate.

The three structural kinds are built here, because valgebra reads each
of them differently: a `TypedDict` as the open set the typing spec assigns it --
the declared keys beside any other `str` key, unless the class or a base it
inherits from says `closed` or `extra_items` -- where vtjson reads a record that
refuses a key the declaration does not name; a `NamedTuple` as a nominal atom;
and a `Protocol` as the record of every member the class declares, where vtjson
reads the hints alone. valgebra holds a method to a callable and a property to
its getter's return annotation, neither of which is a hint, and it refuses a
member declared `ClassVar` or `Final` and a generic `Protocol[T]`, each of which
vtjson decides.

Where valgebra builds no validator for a class that is an instance check, the
layer asks vtjson's `isinstance` itself. The bare `typing.Union` reaches that:
from 3.14 it is the class of every union object, and valgebra reads it as the
typing form and refuses it.

The consequence worth stating plainly: a `NamedTuple` schema is nothing like the
instance check it resembles. A different `NamedTuple` declaring the same field
belongs, and so does a wider one.

Hints are read once, when the schema is built. A class declaring none constrains
nothing and admits every value — including a bare `collections.namedtuple`,
which admits every tuple. Refusing that would be a divergence, and the refusal
vtjson does make is narrower: a class carrying no annotations at all, and, once
the schema is compiled, anything carrying them that is not a class.

`_declared_fields` reads the hints as vtjson's `_to_dict` does, for every
structural kind and for `protocol`: with their qualifiers and their `Annotated`
metadata kept, and presence decided by the class's own `__total__` and a
`Required` or `NotRequired` at the top of a hint, which is stripped. A field of a
total class is required unless it says `NotRequired`, and one of a class that is
not total is optional unless it says `Required`. vtjson reads only `typing`'s
qualifiers and never asks `__required_keys__`: a field a total base declares is optional in a subclass declared `total=False`, and a qualifier
written as a string under `from __future__ import annotations`, which the class's
own key sets cannot see, still counts. Read against a mapping, the fields are the
dict schema vtjson builds from them, each named as written, so a field named `a?`
is a required key ending in `?`.

## A generic is read by what its origin is

vtjson does not privilege the builtins. A `Mapping` subclass gives a mapping over
two arguments, any other `Container` subclass a collection over one, and the
value must be an instance of the origin as well. So `Sequence[int]`,
`Mapping[str, int]`, `deque[int]` and `OrderedDict[str, int]` are ordinary
schemas.

valgebra builds its container nodes from the builtins, so an origin outside them
gets the same treatment as a container literal written in a foreign class: the
shape is decided by the equivalent builtin over a converted value, and the origin
by an atom beside it. A value that will not convert is not one the origin admits.

The value's class is asked `isinstance` and nothing else, whatever the class
declares of its own, so the atom is `instance_of` rather than the class handed to
valgebra, which reads a dataclass's or a `NamedTuple`'s fields, and refuses one a
type parameter names. A container literal written in a foreign class demands its
class the same way.

A tuple's arguments are the elements of a tuple written out, as vtjson reads
them: `tuple[int, str]` is `(int, str)`, a `...` anywhere but last is dropped, and
laxness frees the positions after the declared ones.

A `Literal` is the union of its arguments, each a schema of its own, as vtjson
reads it. The typing spec allows a constant alone there, and valgebra reads each
argument as that constant, so the two part on any argument vtjson has a rule for:
a float is a tolerance, a class an instance check, a member of an enumeration that
is a list or a dict a container, and one that can be called a predicate.

An origin naming neither kind, and neither a union nor a `Literal`, is one vtjson
has no rule for. It falls through to what vtjson does with any other schema, a
call if the form is callable and equality otherwise, and `_unplaced` is that
fallback. valgebra is not asked first, since it has a reading of its own for many
of these forms, the set the typing spec gives each, and a release that reads one
more would replace the call without a test turning red:

- `Box[int]` for a generic dataclass, whose call builds a `Box`, so the schema
  admits every value. valgebra reads the class met with its fields.
- `Pair[int]` from `type Pair[T] = list[T]`, whose call raises, so the schema
  admits nothing. valgebra reads the alias's body, `list[int]`, for `typing`'s
  alias class and `typing_extensions`' alike.
- `NotRequired[int]`, `Required[int]` and `ReadOnly[int]`, whose call raises.
  valgebra reads each as the type it qualifies. The only place vtjson reads a
  qualifier is the top of a structural class's hint, where `_declared_fields`
  strips a `typing.Required` or `typing.NotRequired` before the hint is
  translated.
- `Callable[[int], int]`, `typing.Sized` and `typing.Hashable`, whose call raises.
  valgebra reads each as the class of values that have the method.

`Generic` itself reports an origin, and vtjson reads it by the class arm, as an
instance check.

## A schema of a caller's own

vtjson documents two bases to derive a schema from, and they are two kinds of
thing, which the layer reads as such.

**`compiled_schema` is a predicate.** Its `__validate__` answers the empty string
for a member, so `{ v | s.__validate__(v, name, strict, subs) == "" }` is the set,
indexed by the mode. That is the opaque atom valgebra's algebra already holds, and
`_hooked` is what reads it, as it reads any object carrying the hook: it folds
nothing and the relations decline it, since it is code that need not answer from
the value alone. The base adds no set. It adds the class written bare, which vtjson
instantiates, and a name for what `compile` gives.

**`wrapper` has no set of its own.** It denotes what its `__compile__` gives, as a
reference denotes its definition, so the translator reads through it and nothing
of it reaches the validator. That is a term rewrite written in Python, which is how
every construct here is written.

`_compile` is what a `__compile__` calls. The table vtjson passes it is opaque by
its documentation, and `_Recursion` holds what that table holds, so the layer takes
it and does not read it, and a schema reaching itself through a caller's wrapper is
the same fixpoint. A build made during a translation may hold the back edge of a
fixpoint being closed, so `_Compiled` keeps only a build made outside one: a hook
holding a compiled schema asks it later, when that edge would be unresolved.

Every construct is an instance of the base vtjson gives it, so it hashes by its
identity as vtjson's do, and `{ge(0): int, ge(0): str}` holds two keys.

## A dict key is a constant only if it compiles to one

vtjson compiles each key and reads it as a key the value must carry only where
that gives a constant. Anything with a rule of its own is a clause over the keys
it matches: a class, a construct, a typing form, a union in either spelling, a
callable, and a container, bytes among them since only text is exempt from being
a sequence. `_is_key_schema` asks that. So `{int | None: str}` says nothing about
a mapping with no such key, where `{1: str}` says the mapping has a `1`.

A constant is looked up in the mapping, so `{1.5: int}` names the key `1.5` and no
float near it. A float inside a key schema, `Annotated[object, 1.5]` or a `NewType`
of `1.5`, is compared, and carries the tolerance a float value does. `_constant` and
`_translate` are those two readings.

Each clause stands alone. Two keys may build one validator, `{int: str, union(int):
bytes}`, and a key either of them admits belongs, so the clauses are joined rather
than the later replacing the earlier.

## Strictness travels with the translation

`compile` leaves the mode open, since vtjson takes `strict` when a compiled schema
validates. `_Compiled` builds each mode once, when it is first asked for, and
`is_valid` reads the strict build without going through `__getattr__`. vtjson
reads the schema when it compiles it, so the first build copies each container it
reads and the second reads the copies: a schema changed after `compile` is the
schema that was compiled, whichever mode asks.

vtjson threads strictness as a call-time flag, so it reaches every record the
schema names wherever that record is written. This layer settles it while
building, which means `open_records` has to be carried through **every**
recursive call: container arms, alias arguments, `Annotated` metadata, and the
leaf.

The rule strictness expresses: laxness frees only what a schema does **not**
declare — a key no clause claims, a position after the declared ones. A typed
catch-all is a clause either way, so neither mode may discard it.

Nesting follows vtjson without a flag, and the mechanism is worth knowing: a
wrapper builds a validator, a validator carries the mode it was built with, and
translating a built validator yields it unchanged. So an enclosing wrapper cannot
reach inside one and the innermost mode stands — which is what vtjson's call-time
flag arrives at by another route.

### A combinator is not a wrapper

That mechanism settles strictness the moment a validator exists, so anything
that builds one eagerly becomes a barrier. Only `lax` and `strict` may be: a
`union`, an `ifthen`, a `set_name` sits *between* a wrapper and a record, and
vtjson's flag goes straight through it.

So a construct carrying a schema does not translate it when it is called. It
returns a `_Deferred` — everything it needs except the mode — and `_translate`
supplies the mode when one is known. A construct used on its own still answers
as a validator, from a strict build.

**Argument checks stay eager.** A construct refuses malformed arguments when
the schema is written, not when a value arrives. Deferring the whole body would
move a `SchemaError` off the construction path, which is the guarantee the
check exists for. What a construct *carries* is the other way round: vtjson
refuses it when it compiles the schema, so a carried schema vtjson refuses is
refused when the schema is validated, under every construct and wrapper alike.

**`lax`, `strict` and `set_label` settle the mode rather than carry it.** Each
is deferred like any construct and builds with its own mode whatever it is
handed, so the innermost wrapper decides. vtjson validates a labeled schema
strictly whatever the ambient flag says, so an enclosing `lax` does not reach
the record inside and neither does `validate(strict=False)`.

A `_Deferred` is also a schema when it appears as a *dict key*, where the
question is whether a key constrains other keys or is one. It constrains, the
same as any other construct written there.

## A key is read for what it spells

vtjson reads every key of a dict schema, and every name `fields` takes, through
`_canonize_key` before anything else: a trailing `?` marks a string optional and
is dropped, and a `\?` ending a string longer than two characters is a literal
`?` ending a required one. `optional_key(key, _optional)` says the same for a
key of any type, its text taken as written. `_read_key` is that reading.

A string key is its text, whatever its class: a member of an enumeration of strings
names the key its value spells, and `str` of it, which gives the member's own name, is
not asked.

Then the key itself is read. A constant is a key the mapping carries unless it
is optional, and anything else is a clause over the keys it matches, which no
optional mark reaches. A constant spelled twice, `"a"` beside `"a?"`, is one
key: required if either spelling says so, holding the schema written last, as
vtjson's dict holds it. `_entries` reads a dict's keys this way.

valgebra's dict literal spells a string field by its name and marks an optional
one with a trailing `?`, stripped once, so an optional `a?` is `"a??"`. A
required string ending in `?` has no spelling there. It is built the way a
constant of any other type is: a clause keyed by its own value, and a presence
check beside the mapping.

## Both spellings of a union

`X | Y` and `Union[X, Y]` do not report the same origin on every supported
interpreter, and a union is built from the *translated* arguments rather than by
subscripting `Union`. Both facts are interpreter-shaped; see
[04-interpreters.md](04-interpreters.md).

## A schema translated for a call is kept

vtjson compiles the schema on every call of `validate` and `safe_cast`, and on
every `isinstance` of a `make_type` class, so a schema a caller changes in place
between two calls is read as it stands at each. `_translated_for_a_call` keeps a
translation for the schema it was made from, by the schema's identity and its
strictness, and serves it while every container the translation read holds the
very items it held. A container whose items changed translates the schema again.

The translation itself records what it reads, in `_Recursion.read`, so a container
is watched wherever a schema can hold one: in `Annotated` metadata, a generic's
argument, a `NewType`, an alias, the hint of a structural class. A scan of the
schema beside the translation would have to know each of those places, and would
serve a stale translation at the one it missed.

The items are held and compared by identity. Two equal items may be two schemas,
`1` and `True` among them, and an identity remembered without its object is free
for the object built in its place.

A compiled schema answers with its own build, which no change reaches, and takes no
place in the table.

A schema holding a caller's own `wrapper` is never kept, since vtjson asks its
`__compile__` on every call. The table keeps the latest `_KEPT` schemas, so a
fresh literal written at each call cannot grow it. `compile` is the way to
translate once whatever changes after, as vtjson's compiled schema is.

## A schema that contains itself

A container already being translated is a **back edge**, not a subtree to
descend into. valgebra's `recursive` fixpoint supplies the placeholder that
stands for it, and the set is the *least* fixpoint — so a shape reachable only
through infinite nesting has no finite member, and `x = [x]` admits nothing.

Cycles are found by trying rather than by scanning. The descent runs as if the
schema were finite, keeps the containers on the current path, and re-entering
one raises; the outermost call records that container and starts again. An
acyclic schema — every schema anyone writes — pays for the path set and nothing
else. Scanning the whole schema first was measured at around 80% of the
translation cost, against a few percent for this:

```bash
uv run python -c "import timeit, vtjson_compat as vg; s={f'f{i}': int for i in range(40)}; print(timeit.timeit(lambda: vg.compile(s), number=300)/300)"
```

The wrapping itself is free when it is not needed: `recursive` collapses to the
body when the body never reaches back, so a container that does become a
fixpoint but holds no back edge translates to the node it would have anyway.

A construct named at several places is translated once for each mode, and the
validator serves each of them. One translated while a fixpoint is still open may
hold its back edge, so it is translated again at the next place, and so is one that
asks a caller's own `wrapper`, since vtjson asks it at each.

This is not the labeled recursion the ledger records as unsupported. That is
`set_label` plus validate-time `subs`, a different feature; a dict that simply
holds itself uses none of it.

The fixpoint is valgebra's, and so is how deep it reads a value: a value nested
128 levels against a recursive schema stops the walk with `recursion_limit`,
where vtjson reads on until Python's own recursion gives out. The ledger records
that as a decision, and `tests/test_ledger_claims.py` measures it.

## A bound vtjson asks of its own order

vtjson asks `bound <= value`, so a bound written in a subclass of a builtin
answers by its own comparison. valgebra's walk reads such a bound by the value it
stores, so `_ordered` and `size` ask vtjson's question with a predicate there, and
at a `nan`, which valgebra refuses to build. A bound in the builtin itself is a
node, as is every other.

## Arguments are checked when the schema is built

A bound that cannot be compared against, a pattern that will not compile, a
generic carrying the wrong number of arguments: each denotes no set of values and
raises `SchemaError`, as it does in vtjson.

The check is not cosmetic. A bound nothing orders against, handed to valgebra,
is decided by valgebra's rules rather than vtjson's: `Ge(object())` builds a
refinement that admits no value, and `Ge(None)` is refused with
`NotImplementedError` — a constant verdict with no explanation, or a refusal
that is not the `SchemaError` vtjson raises. How a bound is written matters as
much: valgebra reads a constraint off the `annotated_types` vocabulary alone and
ignores a marker of any other class, whatever attributes it carries, so a bound
written that way constrains nothing and the refinement widens to **every**
value. `markers` in `_valgebra_api.py` writes every bound as that vocabulary's
marker.

A bound alone narrows `object`. One that follows a builtin class in a meet,
`intersect(int, ge(0))` or `Annotated[int, ge(0)]`, is written on the class, as
`Annotated[int, Ge(0)]`, where the class and its bounds are the whole meet
(`_meet`). The set is the same, and valgebra checks it as one node. It refuses to
build one for a bound the class has no order or no length for, and that meet, which
admits nothing, stays a meet.
