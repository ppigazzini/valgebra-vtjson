# Changelog

All notable changes to valgebra-vtjson are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- A failed check is named as vtjson names its schema. valgebra 0.0.36 names a
  failed predicate by its callable, and the layer's checks are functions of its
  own, so a refusal read `expected a passing _called.<locals>.called` for
  fishtest's `total_games_must_match` and `a passing div.<locals>.check` for
  `div(3, 1)`. Each check takes the name vtjson's message gives its schema: a
  caller's callable its own name, a construct the call that made it,
  `div(3,remainder=1)`, or the `name` it was given, and a float constant
  `close_to(1.5)`. The name is composed where the schema is written, so no value
  pays for it.

- `validate` and `safe_cast` keep a schema's translation and serve it while
  every part a caller may change in place holds what it held, so a schema
  changed between two calls is read again, as vtjson reads it. vtjson compiles
  the schema on every call: for a record of an integer, a string and a list of
  strings, `validate` takes 11,400 instructions here and 284,000 there (CPython
  3.15.2). A schema holding a caller's own `wrapper` is translated on every
  call, and the table keeps the latest 64 schemas.

- A schema is translated in fewer steps. A record of three fields compiles in
  53,100 instructions, where vtjson's `compile` takes 254,000, so a schema
  written at each call, which no table can keep, is validated in 66,700 against
  291,000. A builtin is translated by its class, a record of plain names is
  handed to valgebra as it is, and a construct named at several places is built
  once for each mode. A class and a constant reach valgebra as they are written,
  so a record of fifty fields compiles in 134,000 instructions, where a
  validator for each takes 247,000. A kind is asked of a tuple of classes, never
  of a union, which `A | B` builds at every call, and a list of one item is
  bounded by `MinLen` and `MaxLen`, which valgebra reads without the Python of a
  `Len`.

- A builtin class met with bounds alone is one refinement: `intersect(int, ge(0))`
  and `Annotated[int, ge(0)]` reach valgebra as `Annotated[int, Ge(0)]`, which it
  checks as one node, and a list of them by one loop. A list of a hundred
  integers under it checks in 6,536 instructions, where the meet takes 9,100.
  Every value is decided as before; one that breaks two bounds of one side,
  `size(1, 3)` beside `size(2)`, may be told of the other.

- A refusal costs a third less. The message is written from the one failure
  valgebra lists, where it asked the error for each part: `validate` refuses a
  record of three fields in 28,300 instructions, against 42,500, and vtjson in
  47,000.

- A construct asks Python only what valgebra cannot decide. `regex` runs `re`'s
  own method and is asked of strings alone; `keys`, `one_of` and `at_least_one_of`
  tell a dict by its class; `ifthen` with no else-branch asks its condition at
  most once; `fields` and `protocol` ask each attribute's schema directly; and a
  mapping keyed by a `regex` leaves its named fields, and its values where the
  pattern is the one clause, to valgebra. Its keys are asked of the match
  itself: ten of them check in 23,000 instructions, and in 24,800 beside a name.
  A lax record of ten names, which frees its undeclared keys, decides ten of
  them in 2,690.

- `ip_address` reads an IPv4 address by a pattern of the text `ipaddress` reads
  as one, in 2,600 instructions where `ipaddress` takes 19,100, and asks any
  other text whether it is an IPv6 address alone.

- Three or more places of a list that hold one refinement are one list under a
  bound, the same set, which valgebra reads in one loop: five of `intersect(int,
  ge(0))` check in 1,700 instructions, where five places take 2,700. A list of
  another length is refused there as `too_short` or `too_long`, in place of
  `list_length`.

- A refusal names the place a value failed as vtjson does: its message opens
  with the name `validate` was given and the path as vtjson spells it,
  `request['worker_info']['worker_arch']: expected ...`, where it opened with
  valgebra's `at worker_info.worker_arch:` and dropped the name; `safe_cast`
  names `object`, and a compiled schema's `__validate__` the name it is asked
  with. The failure's `code`, `path`, `expected` and `value` are valgebra's, as
  they were.
  A refused key is told apart from the value under it, as valgebra 0.0.46 tells
  it: `{int: str}` refuses `{"a": "x"}` at `object['a'], key`.

- A refusal carries one failure, as vtjson's does. `validate`, `safe_cast` and
  a compiled schema's `__validate__` report the first failure of valgebra's
  report and stop the walk there, through valgebra's `limit`, `safe_cast` as
  `ensure(obj, limit=1)`, which hands a member back as itself, where they
  reported every failure the value holds: a value wrong at four places raised
  four violations, though the ledger names one. The failure reported is
  valgebra's first, so a value wrong at two keys may be told of another key
  than vtjson names.

- The package claims no `Typing :: Typed`: it ships no `py.typed`, and its
  annotations are partial, so a type checker reading it as typed would read the
  unannotated half as checked.

- The `formats` extra asks for dnspython 2.9.2 or later, the release the
  differential suite runs on.

- Python 3.11 or later, the floor valgebra sets, through 3.15. Every interpreter
  from 3.11 to 3.15 and the free-threaded 3.14t and 3.15t run the differential
  suite, and every test reaches the outcome it reached under the 3.10 floor.

- valgebra 0.0.46 or later, with no upper bound: a ceiling cannot be lifted
  from a published version, so a valgebra release installs beside the layer the
  day it is published, as valgebra names a companion's floor. 0.0.33 and 0.0.34
  add answers to relations, which the layer asks none of. 0.0.35 holds an
  integer bound exactly to 1,024 bits, names the depth a value refused at the
  walk's bound reached, and lets `validate` stop after a given number of
  failures. 0.0.36 lets `ensure` stop so too, and names a failed predicate by
  its callable's qualified name where it read `a passing predicate`. 0.0.37
  names a union's predicate branch and a raised predicate by the callable, and
  asks a predicate beside a validator only of a value the validator admits.
  0.0.38 answers as 0.0.37 does at fewer instructions and adds no node and no
  name. 0.0.39 decides a record against a mapping whose keys split `str` by a
  pattern, an answer to a relation, which the layer asks none of. 0.0.40 answers
  as 0.0.39 does at fewer instructions, adds no node and no name, and refuses
  under `is_valid` a list of a `Literal` union past the walk's depth bound, which
  `validate` refused already. 0.0.41 answers more relations, which the layer asks
  none of. 0.0.42 answers more of them, asks a predicate after every set beside
  it, and reports a value tagged for one record of a union against that record.
  Over unions and intersections of a caller's check with a kind, a bound, a
  pattern, `div` and `close_to`, and over a union of tagged records, each check
  runs as often and each refusal reads as on 0.0.41. 0.0.43 answers more
  relations, takes out names the layer never used, and compares a bound with
  what a value of a builtin's subclass holds: `ge(1)` admits an `int` of 2 whose
  own comparisons are reversed, which vtjson refuses, as `docs/03-conformance.md`
  records. A value refused by an `ifthen` or a `cond` whose branches are records
  told apart by a constant is told of the branch its constant names, where 0.0.42
  mostly named the constant, as vtjson does; the page records that too. Every
  other refusal compared reads as on 0.0.42, and each check runs as often.
  0.0.44 answers more relations, and refuses a value of a union of records told
  apart by a constant at that constant, naming every record's, where no record
  holds the value's; 0.0.43 reported one of the records.
  It reads the constant through an `intersect` of a record and a check, and
  through a `union` or a conditional inside the union. The code there is
  `union_error`, where 0.0.43 gave the code of the record it reported, and the
  page records the row. No verdict differs from 0.0.43's, and each check runs as
  often. 0.0.45 answers more relations, and under it `validate` and `safe_cast` run
  each check of a union once on a refused value that is no dict, where 0.0.44 ran
  it twice: `union(check, div(3))` asks the check once of `"a"`. Over 2,159 schemas
  asked of 81 values each, every verdict and every refusal reads as on 0.0.44, and
  no check runs more often. 0.0.46 refuses a marker of `annotated_types` and a
  compiled pattern written where a schema goes, each of which the layer hands it
  as the constant vtjson reads, and a predicate that answers only when awaited,
  which the layer calls and judges by its answer's truth, as vtjson does. It
  writes a refused value from its start and in its own key order, tells a
  refused key from the value under it, runs a check in a union once on a refused
  dict too, and keeps what a recursive schema answers of a value until the call
  ends: on six nested records, each inner one read by three arms of a union,
  `is_valid` runs a check inside at most twice a record, where vtjson runs it
  364 times. Over 9,180 schemas asked of 81 values each, every verdict, code and
  path is as on 0.0.45 and no check runs more often, `Literal` apart, whose
  reading is an entry under Fixed.

    `docs/06-performance.md` counts instructions on 0.0.46, and its table is timed on
    0.0.46, on CPython 3.15.2 against vtjson 2.3.0's compile-once path: the layer checks
    a passing value 18.1x (a bounded int) to 85.0x (ten thousand ints) faster, and a regex
    format, which both match with Python's `re`, 6.1x faster. Each check and each refusal
    counts within 2% of 0.0.45 or fewer, but for a `regex` on a string it admits, 11%
    more: valgebra asks an answer that is no `bool` whether it has still to run.

- valgebra 0.0.29, below 0.0.30. 0.0.29 changes no answer, no message and no
  error code of 0.0.28: its own source differs in comments alone, and its wheels
  build on the newest regex, regex-automata, regex-syntax and smallvec. Every
  test reaches the outcome it reached on 0.0.28: 24,819 tests on 3.14, 3.15 and
  the free-threaded 3.14t and 3.15t, 24,818 on 3.13, 24,784 on 3.12 and 24,693
  on the 3.11 floor, against the pinned oracle.

- valgebra 0.0.28, below 0.0.29, taken from 0.0.26: no release of the layer
  takes 0.0.27. What 0.0.27 fixes lies in relations and in questions asked
  inside a `recursive` builder, neither of which the layer asks, and 0.0.28 adds
  no node, no annotation form and no fix. What reaches a caller is how often a
  custom check runs. A dict whose schema holds a typed catch-all, `{"a": check,
  "b": int, str: int}`, reads `b` before it runs the check of `a`, whichever
  order the schema or the value names them, and `validate` explaining a refusal
  resumes where the first pass stopped. A value refused at `b` runs the check no
  time under `is_valid` and once under `validate`, where 0.0.26 ran it once and
  twice when the value named `a` first; one refused at an undeclared key runs it
  once under each, where 0.0.26 ran it once and twice. A value that passes, and
  a dict with no catch-all, run it as before. Every test reaches the outcome it
  reached on 0.0.26: 24,819 tests on 3.14, 3.15 and the free-threaded 3.14t and
  3.15t, 24,818 on 3.13, 24,784 on 3.12 and 24,693 on the 3.11 floor, against
  the pinned oracle.

    `docs/06-performance.md` is measured on it on CPython 3.15.2, with 0.0.26
    interleaved in the same session. In runs that do not overlap, the
    ten-thousand-element `[int, ...]` reads 25% faster, the bounded int 8%, the
    prefix and tail 7%, the nested record 2% and the 50-field record 1% faster,
    and the heterogeneous mapping 3% slower; the scalar, the union, the mapping,
    the deep nesting and the format land within the spread of their runs.

- valgebra 0.0.26, below 0.0.27. What 0.0.26 changes decides `subset` and
  `not_subset` questions the layer does not ask, and it adds no node and no
  annotation form. What reaches a caller is a failure's message, which the layer
  raises as valgebra writes it: a key past eighty characters is written there as
  its first eighty, `['kkk...]`, while each `path` in `errors` keeps it whole,
  and long text is summarized from its head. Every test reaches the outcome it
  reached on 0.0.25: 24,819 tests on 3.14, 3.15 and the free-threaded 3.14t and
  3.15t, 24,818 on 3.13, 24,784 on 3.12 and 24,693 on the 3.11 floor, against
  the pinned oracle.

    `docs/06-performance.md` is measured on it on CPython 3.15.2, with 0.0.25
    interleaved in the same session: the ten-thousand-element `[int, ...]` reads
    29% slower, in runs that do not overlap, the prefix and tail 5% slower, and
    every other family lands within or beside the spread of its runs. The 3.15
    wheel alone reads the list slower: under cachegrind it runs within 0.2% of
    0.0.25's instructions per check, and on CPython 3.11 to 3.14 the two releases
    read the list alike, so the time lies in how that wheel is built, not in the
    work it does or in the layer.

- valgebra 0.0.25, below 0.0.26: a valgebra minor is a breaking release to the
  layer, so each is taken by a release of the layer, with its suite run on it,
  rather than by a resolver the day it lands. Most of what 0.0.25 changes decides `subset` questions
  the layer does not ask. Its map form keys a clause by a length or a pattern
  written over every value and met with `str`, so a dict keyed by
  `intersect(str, size(...))` keeps the native form, where 0.0.24 refused that
  key and the dict ran its clauses beside the mapping; every other key vtjson
  narrows still runs beside it. Every test reaches the outcome it reached on
  0.0.24: 24,819 tests on 3.14, 3.15 and the free-threaded 3.14t and 3.15t,
  24,818 on 3.13, 24,784 on 3.12 and 24,693 on the 3.11 floor, against the
  pinned oracle.

    `docs/06-performance.md` is measured on it on CPython 3.15.2, with 0.0.24
    interleaved in the same session: the ten-thousand-element `[int, ...]` reads
    23% faster and the scalar 12% faster, the heterogeneous mapping 8% slower,
    each in runs that do not overlap, and every other family lands within or
    beside the spread of its runs.

- valgebra 0.0.24 or later. Most of what it changes decides `subset` questions
  the layer does not ask. Its map form keys a clause by a `str` narrowed by a
  pattern or a length, where it refused one, and no key vtjson narrows reaches it
  as one, so those dicts keep their clauses beside the mapping. Every test reaches
  the outcome it reached on 0.0.23: 24,819 tests on 3.14, 3.15 and the
  free-threaded 3.14t and 3.15t, 24,818 on 3.13, 24,784 on 3.12 and 24,693 on the
  3.11 floor, against the pinned oracle.

    `docs/06-performance.md` is measured on it on CPython 3.15.2, with 0.0.23
    interleaved in the same session: the ten-thousand-element `[int, ...]` reads
    32% slower, runs that do not overlap, and every other family lands within the
    spread of its runs.

- valgebra 0.0.23 or later. Most of what 0.0.21 through 0.0.23 change decides
  `subset` questions the layer does not ask, and building a validator runs none of
  them. What reaches the layer is a reading of a generic class applied, a refusal
  of bare `Generic` and of a length bound past `sys.maxsize`, and each is closed
  above. Every test reaches the outcome it reached on 0.0.20: 21,212 tests on 3.14
  and on the free-threaded 3.14t, 21,211 on 3.13, 21,177 on 3.12 and 21,087 on the
  3.11 floor, against the pinned oracle.

    `docs/06-performance.md` is measured on it on CPython 3.15.2, the newest release
    the classifiers claim, with 0.0.20 interleaved in the same session: the format
    family reads 4% faster and the heterogeneous mapping 1% faster, runs that do not
    overlap, and every other family lands within the spread of its runs.

- valgebra 0.0.20 or later. Its relations decide `subset` questions the layer
  does not ask, and building a validator runs none of them; it reads a marker
  class answering through a `__getattribute__` of its own, and the layer
  translates every `Annotated` item before valgebra reads it. Where valgebra
  reads a list through a copy, on CPython 3.10 and 3.11, it holds the collector
  off for the copy, so a finalizer emptying the list under it cannot end the
  process. Every test reaches the outcome it reached on 0.0.19: 2,025 tests on
  3.14 and on the free-threaded 3.14t, 2,024 on 3.13, 1,990 on 3.12, 1,899 on
  3.11 and 1,685 on the 3.10 floor, against the pinned oracle.

    `docs/06-performance.md` is measured on it, with 0.0.19 interleaved in the
    same session: the heterogeneous mapping `{str: int, int: bool}` reads 45%
    faster, the fifty-entry `{str: int}` 29% faster and the prefix-and-tail
    list 7% faster, runs that do not overlap, and no family reads slower.

- valgebra 0.0.19 or later. valgebra reads the walk inside a complement in
  Kleene's strong logic: a part that refutes a value refutes it whatever a part
  beside it stopped on, where the walk answered by the part it met first. A
  walk stops at a callable that raised and at the bound on how deep it reads a
  value; vtjson reads a raising callable as a failure and a deep value to its
  last level. On 0.0.18 `complement`, `ifthen` and `cond` refused a list or a
  tuple whose first element stopped the walk and whose second refuted, which
  vtjson admits, and admitted a member whose union of scalars sat at the bound,
  which vtjson refuses. On 0.0.19 each reaches vtjson's verdict through the
  nodes the layer already builds, and no other verdict moves: the suite passes
  1,408 tests on 3.14 and on the free-threaded 3.14t, 1,407 on 3.13, 1,385 on
  3.12, 1,294 on 3.11 and 1,289 on the 3.10 floor, against the pinned oracle.

    `docs/06-performance.md` is measured on it, with 0.0.18 interleaved in the
    same session: the heterogeneous mapping `{str: int, int: bool}` reads 58%
    slower, in valgebra's own walk of the map, and the prefix-and-tail list
    10% faster, runs that do not overlap; every other family lands within the
    spread of its own runs.

- valgebra 0.0.18 or later. valgebra reads a subscripted type alias as the
  alias's body with the arguments in place, `Pair[int]` from `type Pair[T] =
  list[T]` as `list[int]`, for `typing`'s alias class and `typing_extensions`'
  alike. vtjson has no rule for one, so it calls the alias, and the call raises
  on every value. On 0.0.18 the layer admitted what vtjson refuses wherever
  such an alias was written; it sends a subscripted alias to the fallback
  vtjson takes without asking valgebra. valgebra refuses a callable where a
  schema goes, and every predicate the layer builds reaches it as `Annotated`
  metadata, which it calls, so every other verdict is the one the layer
  reached on 0.0.17: the suite passes 1,393 tests on 3.14 and on the
  free-threaded 3.14t, 1,392 on 3.13, 1,370 on 3.12, 1,279 on 3.11 and 1,274
  on the 3.10 floor, against the pinned oracle.

    `docs/06-performance.md` is measured on it, with 0.0.17 interleaved in the
    same session: the union, the bounded refinement and the nested record read
    6 to 7% faster, runs that do not overlap, and every other family within the
    spread of its own runs or below it.

- A dataclass is valgebra's `instance_of`, the class's instances whatever their
  fields hold, where it was a predicate asking `isinstance`. It is the set
  vtjson reads and the layer already decided, so no verdict moves, and valgebra
  decides it natively: on CPython 3.14.7, 36 ns against 68 ns for one value,
  and 1.4 ns against 33 ns per element of a list. A class valgebra cannot read
  at all, the bare `typing.Union`, is still asked through a predicate.
- valgebra 0.0.17 or later, and `annotated-types` 0.8 or later at run time.
  valgebra reads a constraint off the `annotated_types` vocabulary alone and
  ignores a marker of any other class, so every bound the layer wrote as an
  object carrying `ge`, `lt` or `min_length` constrained nothing on 0.0.17:
  `gt`, `ge`, `lt`, `le`, `interval`, `size` and a one-element fixed sequence
  each admitted every value. Each bound is written as that vocabulary's marker.
  valgebra reads a typing form in metadata as metadata it ignores rather than
  calling it, and vtjson calls every callable schema, so `Iterable[int]` and a
  generic alias reach valgebra through a function that makes the call. With
  both, every verdict is the one the layer reached on 0.0.16: the suite passes
  1,325 tests on 3.14 and on the free-threaded 3.14t, 1,324 on 3.13, 1,310 on
  3.12, 1,257 on 3.11 and 1,252 on the 3.10 floor, against the pinned oracle.

    `docs/06-performance.md` is measured on it: every family reads at or
    above its 0.0.16 ratio, the bounded refinement 15.8 times vtjson's speed
    where it read 14.0 and the heterogeneous mapping 69.9 where it read 64.9.

- valgebra 0.0.16 or later. No membership the layer asks about changes, so
  every verdict is the one it already reached: 632 rows pass on 3.11 through
  the newest interpreter and on the free-threaded build, 630 on the floor,
  against the pinned oracle. valgebra reads a `Protocol` as the record of every
  member it declares, a method and a property among them, where it read an
  `isinstance` check; vtjson reads the type hints alone, and the layer builds
  a `Protocol` schema from the hints itself, so no verdict here turns on it.
  The release's two fixes are a relation the layer does not ask and the
  explaining pass of a union's record and class branches, which runs only for
  a value the union refuses: `validate` admits a member of a union with a
  dataclass branch without running the value's `__repr__`, where it ran it once
  for each such branch before the one that matched. A union of dict schemas
  ran none before and runs none now.

    `docs/06-performance.md` is measured on it, against 0.0.15 interleaved in
    the same session: a mapping and a heterogeneous mapping read a third
    faster, 42 and 65 times vtjson's speed where they read 27 and 44, and a
    `[int, ...]` of ten thousand 4 to 14% faster.

- valgebra 0.0.15 or later. No membership the layer asks about changes, so
  every verdict is the one it already reached: 629 rows pass on 3.11 through
  the newest interpreter and on the free-threaded build, 627 on the floor,
  against the pinned oracle. valgebra reads a compiled validator written in
  `Annotated` metadata as a meet with the base, and the layer translates every
  metadata item itself, so no verdict here turns on it. A `ValidationError`
  from `validate` names a key that is not a bare name as a quoted subscript,
  `at ['a.b']:`. The release's other fixes are relations the layer does not
  ask and readings of forms it builds itself, the `TypedDict` among them.

    `docs/06-performance.md` is measured on it, against 0.0.12 interleaved in
    the same session: a record, a mapping and a prefix with a tail read 22 to
    53% faster, and a `[int, ...]` of ten thousand 5 to 7% slower, 119 times
    vtjson's speed where it read 128.

- valgebra 0.0.14 or later. No membership the layer asks about changes, so
  every verdict is the one it already reached: 629 rows pass on 3.11 through
  the newest interpreter and on the free-threaded build, 627 on the floor,
  against the pinned oracle. The release's additions are what a static
  checker reads from a validator and a decision about two classes that lay
  down slots, which the decision procedure makes and the layer never asks;
  its fixes refuse a protocol that inherits `@runtime_checkable` rather than
  carrying it, a form no vtjson schema spells, and give PyPy wheels that
  install on PyPy 7.3 and 8.0 alike and do not die at the walk's depth bound.

    It changes no step of the walk -- the release's instruction gate reads
    every shape at 0.00% against the release before -- so `docs/06-performance.md`
    keeps its 0.0.12 table and the install line that reproduces it.

- valgebra 0.0.13 or later. No membership the layer asks about changes, so
  every verdict is the one it already reached: 629 rows pass on 3.11 through
  the newest interpreter and on the free-threaded build, 627 on the floor,
  against the pinned oracle. The release's fixes sit in the decision
  procedure, which the layer never calls, in how two threads reaching a
  validator's first call together wait, and in a `frozendict` literal on
  Python 3.15, a form no vtjson schema spells.

    It makes parts of the walk cheaper, and `docs/06-performance.md` reads the
    same against it: every ratio lands within the spread of its own runs, so
    the page keeps its 0.0.12 table and the install line that reproduces it.

- valgebra 0.0.12 or later, and a `TypedDict` builds its record from the
  declaration. Every verdict is the one the layer already reached -- 629 rows
  on the newest interpreter and on the free-threaded build, 627 on the floor,
  against the pinned oracle -- and reaching them takes a translation change.
  0.0.12 reads a `TypedDict` as the typing spec does, an open set: a record
  beside a `str` clause. Closing a mapping keeps the clauses it carries, so
  closing that reading leaves the clause in place and the record admits a key
  it does not declare. vtjson reads the same declaration as a record and
  refuses such a key, so the layer builds the record from the declaration,
  where there is no clause to keep.

    The release also decides more of what the layer asks: a record is decided
    against the union of records it splits across, a subject outside every
    branch of a union is refuted rather than left open, and an order bound over
    a base that cannot be compared is refused at build time rather than
    admitting nothing while reporting itself inhabited.

    `docs/06-performance.md` is re-measured against it. The ratios hold, and
    the one that moves is a homogeneous `[int, ...]` over ten thousand
    elements, where the walk is one loop over one element schema.

- valgebra 0.0.11 or later. Nothing it reads changed, so every verdict is the
  one it already reached: 629 rows pass on the newest interpreter and on the
  free-threaded build, 627 on the floor, against the pinned oracle. The release
  is a performance one -- compiling an annotation and building a validator each
  got cheaper, and a record walk got cheaper where the dict carries interned
  keys -- and it fixes a `tuple` subclass overriding `__len__` taking PyPy
  down, which the layer never reached because it builds no such subclass.

  The floor moves because the layer stops calling `Validator.simplify`, which
  valgebra deprecates and removes next. Nothing is lost by dropping it: a
  constructor returns the lattice normal form, so `repr` shows the reduced
  schema and there is nothing left to ask for.

- valgebra 0.0.10 or later. Two of its readings changed under the layer and
  both are absorbed here, so every verdict is the one vtjson reaches:

  - A `TypedDict` denotes an **open** set there, which is the set the typing
    spec assigns it: every dict carrying the declared keys, whatever else it
    carries. vtjson reads the same declaration as a record and refuses an
    undeclared key, so the layer closes what it translates. Strictness was
    already the layer's to apply for every other record it builds; a
    `TypedDict` had been leaning on the underlying default.

  - A clause whose key is **narrowed** -- a `regex`, an `interval`, any vtjson
    construct written as a dict key -- is refused by valgebra's map form, which
    takes a key type or a `Literal` and nothing between. Two narrowed clauses
    can overlap without either containing the other, and that map model does not
    answer such a key twice the same way. Its advice is to check those keys
    beside the mapping rather than inside it, and that is what the layer now
    does, running the clauses it had already compiled. Only a dict carrying such
    a key takes that path; every other one keeps the native form, and what the
    path costs is the structural reading rather than any verdict.

- valgebra 0.0.9 or later. It reads a marker that is itself callable by asking
  it, so a `functools.partial` written as a vtjson predicate keeps the arguments
  bound to it. Under 0.0.8 the layer took the partial's `.func` and dropped
  them, and `partial(eq, 1)` refused every value where vtjson admits `1`.

### Added

- `compiled_schema` and `wrapper`, the bases vtjson documents for a schema of a
  caller's own, and `_compile`, which a `__compile__` calls. A subclass is a schema
  as an instance and written bare, a wrapper closes a cycle through its
  `__compile__`, and `compile` gives a `compiled_schema` whose `__validate__`
  answers as vtjson's does. Every construct is an instance of the base vtjson gives
  it, so two written alike are two dict keys, where they compared equal and one was
  dropped from the caller's dict.

- `tests/test_oracle_api_sweep.py`, this repository's differential sweep of
  vtjson's public API: every public name at every parameter it declares, crossed
  with where the schema sits and how the question is asked, and failing on a name
  or a parameter no row reaches. It is not derived from vtjson's own `test_vtjson.py`.

- A schema that contains itself is a recursive schema. A record holding itself,
  or two that reach each other, denote the least set closed under their shape,
  so a shape reachable only through infinite nesting has no finite member and
  admits nothing.
- A subscripted generic over any `Mapping` or `Container` origin is a container
  schema: `Sequence[int]`, `Mapping[str, int]`, `deque[int]` and
  `OrderedDict[str, int]` decide rather than refusing to build.

### Changed

- valgebra 0.0.8 or later, imported from the `valgebra` package rather than the
  extension module beneath it.
- The differential lane runs a free-threaded interpreter alongside the standard
  builds.

### Fixed

- `Literal[a, b]` is `union(a, b)`, each argument a schema of its own, as vtjson
  reads it. A float there is a tolerance, a class an instance check, a callable
  a predicate, and a member of an enumeration that is a list, a dict or a named
  tuple a container, where valgebra's reading took each as the constant the
  typing spec allows: `Literal[1.5]` refused a float a rounding away, and
  `Literal[int]` raised `NotImplementedError`.

- A member of an enumeration of strings is a dict key by its text, as vtjson reads
  it. `{Color.RED: int}`, where `Color(str, Enum)` holds `RED = "red"`, asked a
  mapping for the key `Color.RED` and refused `{"red": 1}`.

- A float inside a key schema is compared as a float value is, as vtjson compares
  it. `{Annotated[object, 1.5]: int}` and a `NewType` or an alias of `1.5` as a key
  refused a key a rounding away. A float that is itself the key stays exact.

- `validate` and `safe_cast` read a schema changed between two calls wherever it
  holds the container that changed. One in `Annotated` metadata, a generic's
  argument, a `NewType`, an alias or the hint of a structural class was not read
  again, and neither was a tuple or a compiled schema replaced by another at the
  same address, so a value was judged by the schema as it had been.

- `isinstance` against a `make_type` class reads its schema at each call, as
  vtjson does, where it kept the schema first asked.

- A schema changed after `compile` is the schema that was compiled in both modes,
  inside another schema as well as alone. `validate(compiled, obj, strict=False)`
  read it as it stood at that call.

- `unique` refuses an object reached by index alone, which is no `Iterable`, and a
  sequence holding one `nan` twice beside an item that does not hash, as vtjson
  does. It admitted both.

- `size` asks an end written in a subclass of `int` its own comparison, as `gt` and
  the other bounds do, and a `True` bound is asked as vtjson asks it. `size(0,
  _HalfReversed(2))` admitted every sized value where vtjson refuses a shorter one.

- A typing union written as a dict key is a clause over the keys it matches, as
  any other schema is. `{int | None: str}`, `{Optional[int]: str}` and
  `{Union[int, str]: str}` were read as a key the value must carry, and refused
  every mapping. Bytes and a hashable sequence or mapping read the same way, since
  vtjson takes a key for a constant only where it compiles to one.

- `compile` leaves the mode open, as vtjson's does: `validate(compile(schema), obj,
  strict=False)` frees a record's undeclared keys, where the schema stayed strict.

- A subscripted tuple reads as a tuple written out, so laxness frees the positions
  after `tuple[int, str]`, and a `...` anywhere but last is dropped from a list or a
  tuple rather than read as a constant.

- A construct written bare reads as vtjson reads its class. `ge`, `regex` and the
  others needing an argument are a `SchemaError`, `keys` and its like are their own
  call, and `union` and the other wrappers admit nothing, where each was called on
  the value and admitted everything. `anything()` and `nothing()` are calls.

- A `nan` bound refuses every value where it raised `ValueError`, a `Decimal` NaN
  bound is a `SchemaError`, and a bound written in a subclass of a builtin is asked
  its own comparison rather than read as the value it stores.

- Arguments are checked as vtjson checks them: `close_to`'s tolerances, `filter`'s
  `filter_name`, `set_name`'s `reason`, `set_label`'s `debug` and `protocol`'s `dict`
  are a `SchemaError`, and `glob`'s and `magic`'s `name` is taken as it is.

- Two keys that build one validator stay two clauses, `{int: str, union(int):
  bytes}`, where the later replaced the earlier. A regex whose match raises fails
  rather than stopping the walk, so its `complement` admits the value. `make_type`
  names a type as vtjson does, and compiles when a value is first asked about.

- `size` decides at an end past `sys.maxsize`, which `len` cannot answer: a lower
  end admits nothing and an upper end bounds nothing, where valgebra's refusal of
  such a bound raised `ValueError`.

- A subscripted generic vtjson has no rule for is read by vtjson's own fallback,
  a call if the form is callable and equality otherwise, where valgebra has a
  reading of its own that replaced the call: a generic dataclass or class
  applied, `Callable[[int], int]`, `typing.Callable`, `typing.Sized` and
  `typing.Hashable`. Only `Literal`, of the forms with no rule of the layer's
  own, is asked of valgebra. `Generic` is the instance check vtjson makes.

- A generic's origin and the class a container literal is written in are asked
  `isinstance` and nothing else, as vtjson asks. A generic `NamedTuple` applied
  decides where it raised `NotImplementedError`, and a field a dataclass or a
  `NamedTuple` declares narrows nothing.

- Laxness reaches every record a schema names, wherever it is written: a
  sequence's undeclared positions, a class that declares keys, a record inside a
  subscripted generic, and the record a combinator carries. `set_label` is the
  exception, as in vtjson, which validates a labeled schema strictly whatever
  the ambient flag says.
- An empty dict declares no clause, so under laxness every mapping belongs.
- A record keeps the clauses it declares when strictness changes what it admits,
  rather than losing its typed catch-all.
- A constant dict key is a key the mapping must carry; only a key that is a
  schema constrains the other keys.
- A subscripted generic is a schema rather than a callable, and a construct
  written in its `Annotated` metadata constrains the value.
- A container schema written in a class outside the builtins — `UserDict`,
  `Counter`, `UserList`, `deque` — is a container schema demanding that class.
- A class schema is read by what kind of class it is. A `TypedDict`, a
  `Protocol` and a `NamedTuple` are structural: the hints the class declares are
  checked against the value, and the value's own class is not consulted. Every
  other class is an instance check. A class declaring no hints constrains
  nothing, as in vtjson, and only one carrying no annotations at all is refused.
- `close_to` measures the numbers vtjson counts as numbers, so a `Decimal` is
  not one of them.
- `Any` admits every value on every supported interpreter.
- A type variable, a `ParamSpec`, a `TypeVarTuple` and a forward reference
  written as a schema are constants, as in vtjson: each admits a value that
  does not answer `!=` against it, wherever it is written, a `Protocol[T]`
  member among them. Each raised `NotImplementedError` from valgebra, which
  holds none of them as a literal. `P.args` and `P.kwargs` admit the `args` and
  `kwargs` of that `P` and nothing else, where each admitted every value.
- A class valgebra builds no validator for is the instance check vtjson reads,
  wherever it is written: the bare `typing.Union` on 3.14, where it is the class
  of every union object, and a dataclass whose field annotations valgebra
  cannot read -- a type variable, a special form, a name that does not resolve.
  Each raised from valgebra.
- Laxness stops at a set, as in vtjson, which validates every member strictly
  whatever mode is in force: a lax `{(int,)}` refuses `{(1, 2)}`, where the
  layer freed the member tuple's undeclared positions and admitted it.
- An object carrying vtjson's `__validate__` hook decides by it, wherever it
  is written: a class holding the hook as any kind of method, an instance, and
  an object whose `__getattr__` supplies it. The hook is asked first, so a
  dataclass or a `NamedTuple` carrying one is read by it alone, and it is
  called with the strictness in force. The layer read such a class as an
  instance check, or crashed on an object answering every attribute.
- A `NewType` and a `typing.TypeAliasType` are the schema they name, read by
  vtjson's rules, wherever they are written: a `NewType` of `float` admits `1`,
  of `{"a?": int}` admits `{}`, of `ge(0)` refuses `-1`. A `NewType` was called
  as a predicate and judged a value by its truth, and an alias was read by
  valgebra's own rules, refusing `1` for `float`. An alias naming itself is a
  recursive schema.
- A callable vtjson cannot call with one argument is refused with
  `SchemaError`, as vtjson refuses it: one needing two arguments, or none, or
  one only by keyword, and a `typing_extensions.TypeAliasType`, whose instances
  take none. The layer built a predicate that rejected every value.
- A dataclass is the instance check vtjson reads, wherever it is written: an
  instance belongs whatever its fields hold, a field of another type and one
  never set among them. valgebra reads a dataclass with a record of its fields,
  and the layer handed it over, refusing such an instance.
- A builtin generic carrying the wrong number of arguments -- `dict[int]`,
  `list[int, str]`, `set[int, str]`, `frozenset[int, str]` -- is a
  `SchemaError`, as vtjson raises it and as a foreign origin already was. The
  layer let valgebra's `NotImplementedError` out.
- `fields` refuses a schema it carries that vtjson refuses, a callable of two
  arguments or `dict[int]`, as vtjson does. It translated what it carries for
  every value checked, so the refusal became a rejection of every value, and
  each check paid for the translation.
- `lax`, `strict` and `set_label` refuse a schema they carry when it is
  validated, as vtjson refuses it, rather than when the wrapper is called. A
  schema written at import and validated later fails at the same line under
  both. Each still settles its own mode, so the innermost wrapper decides.
- A callable schema that raises is a failure, as vtjson reads it, and so is
  one whose answer raises when its truth is read: `complement`, `ifthen` and
  `cond` admit the value, wherever the callable is written and a generic alias
  vtjson calls, `Iterable[int]`, among them. The raise stopped valgebra's walk,
  and a stop is refused by a schema and by its negation alike.
- A key says it is optional as vtjson reads it, in a dict schema and in
  `fields`: `"a\?"` is the required key `a?`, `fields({"a?": int})` names the
  attribute `a`, and `optional_key` is vtjson's class, marking a key of any
  type, `optional_key(1)` among them. A constant spelled twice is one key,
  required if either spelling is. The layer read `\?` as a field named `a\`,
  read `fields` names as written, and spelled `optional_key` as a string, so a
  key of another type, or a required one ending in `?`, could not be written.
- A `TypedDict`, a `Protocol`, a `NamedTuple` and `protocol` read a class's
  fields as vtjson does: a field is required by the class's own `total` and a
  `typing.Required` or `typing.NotRequired` at the top of its hint, inherited
  fields included, and `Annotated` metadata constrains it. `protocol` dropped
  the metadata and required every field, and a `TypedDict` read
  `__required_keys__`, which a subclass of another totality, and a qualifier
  written as a string, read apart from vtjson. `protocol` refuses a function,
  as vtjson does once the schema is compiled.
- A qualifier vtjson does not read for presence admits nothing, as vtjson's
  call of it does: `Required[int]`, `NotRequired[int]` and `ReadOnly[int]`
  written as a schema, wherever one sits, and inside a structural class
  `ReadOnly`, a qualifier inside `Annotated` or another qualifier, and
  `typing_extensions`' own on a release whose `typing` lacks it. valgebra
  reads each as the type it qualifies, and the layer handed it over.

## [0.0.1] - 2026-08-25

The first version carrying a number. Every entry below is a decision the
layer reaches the same way vtjson does, established by running both.

### Added

- `SchemaError`. A construct checks its own arguments when the schema is
  built and refuses one that cannot express a set of values, as vtjson does.
  Without the check a bound valgebra cannot read contributes no constraint, so
  `gt(None)` admitted every value; a pattern nothing can match rejected every
  value. Both looked like working validators.

### Fixed

- `interval` reads `...` on either end as unbounded, matching `size`.
- The dict-key modifiers constrain a `Mapping`. Counting with `in` admitted any
  container holding the candidate, and a non-mapping satisfied `at_most_one_of`
  and a zero-arity `keys`.
- A bare float constant is a tolerance rather than an identity, at every
  position a constant can appear. A float *key* stays exact, as in vtjson.
- `div` counts `(value - remainder) % divisor`, which is the class `remainder`
  represents. A third of its legal argument space decided differently.
- `float_` and `number` each carry both spellings vtjson accepts, bare and
  called.
- `ifthen` reads `else_schema=None` as no else-branch. Translating the `None`
  demanded the value *be* `None`, inverting the construct.
- A dict key claimed by more than one clause belongs when any of them admits
  the value, so a named field its own catch-all also claims has two ways to
  pass.
- A container schema carries the class it is written in: an `OrderedDict`
  schema admits no plain `dict`, and a named tuple schema no plain tuple.
- A value that raises while being inspected is reported as a failing value
  rather than as a broken predicate, and `unique` compares members it cannot
  hash instead of rejecting them.
- The construct signatures are vtjson's, argument names included, so a call
  written by keyword ports unchanged. `make_type` carries `subs` and
  `optional_key` carries `_optional`; `cond` carries no `default`, which vtjson
  has no equivalent for.
- The recursion an error points at is `recursive`, and each optional
  construct's `ImportError` names the extra that provides it.

[Unreleased]: https://github.com/ppigazzini/valgebra-vtjson/compare/v0.0.1...HEAD
[0.0.1]: https://github.com/ppigazzini/valgebra-vtjson/releases/tag/v0.0.1
