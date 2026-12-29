# Performance: vtjson versus valgebra

The compatibility layer translates a vtjson-style schema onto valgebra's Rust
core. The same schema therefore validates far faster than under pure-Python
vtjson, while reaching the same accept or reject decision (proven by the
differential suite). This page records that speedup honestly.

## Method

`benches/bench_vtjson_compare.py` runs the same vtjson schema through both
libraries and times a single membership check on a passing value. Both compile
the schema once:

- **vtjson**: `vtjson.compile(schema)`, then `vtjson.validate(compiled, obj)` —
  its compile-once path, no recompilation per call.
- **valgebra**: `vtjson_compat.compile(schema)`, then `is_valid(obj)`.

Both check membership without coercion, so the comparison is like-for-like. The
shapes are the same Python value in both columns, since both libraries read the
implicit forms identically.

The numbers below measure the shipped artifact. A wheel from PyPI is the
LTO+PGO build the release workflow produces, so installing valgebra from the
index is enough; an editable `uv sync` against a `../valgebra` checkout produces
a debug build and understates valgebra by several times.

The interpreter is part of what is measured, and its **build** is part of the
interpreter. A free-threaded build runs single-threaded work slower, and by
different factors for the two libraries, so the figures below are from a
standard GIL build and a comparison across builds is not one.

Every figure is measured on the newest release the classifiers claim, so that
two readings compare: one wheel reads a family slower on one release and faster on
the next. `tests/test_performance_page.py` holds the page, its command and the
lane that smoke-runs the benchmark to that release.

`--python 3.15` does not settle the build. It resolves to whichever 3.15 is
installed, which on a machine carrying a free-threaded one is that — so confirm
the build rather than assuming it:

```bash
uv venv /tmp/bench --python 3.15
/tmp/bench/bin/python -c "import sysconfig; print(sysconfig.get_config_var('Py_GIL_DISABLED'))"
```

`0` is a GIL build and is what these figures were measured on; `1` is
free-threaded, and the numbers below do not describe it. Name an exact
interpreter — `--python cpython-3.15.2` — if the default resolves to the wrong
one.

```bash
VIRTUAL_ENV=/tmp/bench uv pip install "valgebra==0.0.46" "vtjson==2.3.0" \
  "annotated-types>=0.8" pytest pytest-benchmark
VIRTUAL_ENV=/tmp/bench uv pip install -e . --no-deps
/tmp/bench/bin/python -m pytest benches/bench_vtjson_compare.py \
  -o python_files="bench_*.py" --benchmark-min-rounds=200 \
  --benchmark-columns=mean,stddev --benchmark-sort=name
```

## Baseline

AMD Ryzen 7 PRO 7840U (Zen 4 "Phoenix", a 2023-era mobile part) under WSL2 on
Linux 6.18, CPython 3.15.2 standard build, valgebra 0.0.46 from PyPI, vtjson
2.3.0. Mean and standard deviation over at least two hundred rounds of a single
membership check on a passing value, median of three runs, lower is better:

| Family | valgebra | vtjson | valgebra faster by |
| --- | --- | --- | --- |
| Scalar (`int`) | 28 ns ± 13 ns | 784 ns ± 559 ns | 28.2x |
| Union (4 arms) | 34 ns ± 14 ns | 1.89 us ± 2.11 us | 55.5x |
| Refinement (bounded int) | 57 ns ± 22 ns | 1.02 us ± 759 ns | 18.1x |
| Nested record + `[str, ...]` | 84 ns ± 111 ns | 3.02 us ± 1.66 us | 36.1x |
| Format (regex) | 182 ns ± 66 ns | 1.10 us ± 1.41 us | 6.1x |
| Deep nesting (12 levels) | 224 ns ± 87 ns | 6.83 us ± 3.58 us | 30.5x |
| Mapping `{str: int}`, 50 entries | 232 ns ± 191 ns | 14.73 us ± 8.19 us | 63.5x |
| Record, 50 fields | 406 ns ± 167 ns | 10.95 us ± 4.26 us | 27.0x |
| Heterogeneous `{str: int, int: bool}` | 602 ns ± 268 ns | 44.89 us ± 13.73 us | 74.6x |
| `[int, ...]`, 10,000 elements | 14.25 us ± 5.28 us | 1211 us ± 154 us | 85.0x |
| Prefix+tail `[str, int, ...]` | 46.79 us ± 19.60 us | 1232 us ± 175 us | 26.3x |

valgebra is faster on every family. The spread is wide in relative terms — a
per-round standard deviation of a half is ordinary on a laptop under load — and
the **ratio** is the figure that travels, since both columns are measured in the
same rounds and absorb the same noise.

The gap widens with the number of elements checked: vtjson pays per-element
Python interpreter overhead, while valgebra crosses into Rust once per call and
walks the value there. It widens furthest where the element schema is the same
at every position — a homogeneous `[int, ...]` is one loop over one element
schema, where a prefix and a tail is a machine that reads a different schema at
the front.

The **format** family is the narrowest at 6.1x, and it is the one place the two
libraries run the same engine. A pattern is matched by Python's `re` on both
sides, because the compatibility layer holds itself to `re`'s decisions:
valgebra's native `Regex` is a Rust engine whose dialect differs on patterns
both accept, so adopting it would change which strings a schema admits. The
narrow margin is that choice, not a limit of the walk.

## Writing a schema that is cheap to check

A value is checked by valgebra's walk, in Rust, except where the layer asks
vtjson's question in Python. So a schema is cheap where no construct in it is a
predicate, and where it is translated once. Each count is the instructions of one
call under `valgrind --tool=cachegrind`, on CPython 3.15.2 and valgebra 0.0.46, the
difference of two runs of unequal length divided by the calls between them, with one
hash seed and no address randomization. Each run is given its count of calls in six
digits, so the two lay their memory out alike before the first call. The harness calls
through one Python frame, and each count holds the 300 or so instructions of it. They
move with the interpreter and the release, so read them against each other.

**Hold the schema.** For a record of an integer, a string and a list of strings:

| Call | the layer | vtjson |
| --- | --- | --- |
| `compile(schema)` | 53,100 | 254,000 |
| `.is_valid(value)` on the compiled schema | 1,367 | |
| `validate(compiled, value)` | 3,979 | 41,000 |
| `validate(schema, value)`, one `schema` held by the caller | 11,430 | 284,000 |
| `validate({...}, value)`, the schema written at the call | 66,700 | 291,000 |

A refusal costs more, since it is told. The record above, holding `2` among its
strings, is refused by `validate` in 28,300 instructions, and by vtjson in 47,000.

`validate` keeps the translation of a schema it was handed before, by its identity. A
literal written at each call is a new object each time, so it is translated on every
one.

**Choose the construct the walk reads.**

| Schema | Value | Instructions a check |
| --- | --- | --- |
| `union("a", "b", "c", "d")` | `"d"` | 774 |
| `intersect(int, ge(0))` | `5` | 979 |
| `[intersect(int, ge(0)), ...]` | a hundred integers | 6,536 |
| `intersect([int, ...], size(1, 10))` | three integers | 1,203 |
| `intersect(int, lambda x: x >= 0)` | `5` | 1,873 |
| `div(3)` | `6` | 1,830 |
| `regex("[a-z]+")` | `"abc"` | 2,955 |
| `ip_address()` | `"192.168.10.24"` | 2,622 |
| `ip_address()` | `"2001:db8::1"` | 23,900 |
| `unique()` | ten integers | 4,200 |
| `unique()` | ten dicts | 28,300 |
| `email()` | `"a@b.com"` | 144,100 |

- A bound written in a builtin number is valgebra's own (`gt`, `ge`, `lt`, `le`,
  `interval`, `size`). One in a subclass of a number is asked by its own comparison, in
  Python, as vtjson asks it.
- A callable, `div`, `close_to`, `regex`, `glob` and the formats are Python for each
  value: a callable costs a frame, a `regex` a match of Python's `re`, and `email` its
  package. A kind beside one is asked first: the integer `5` costs 2,017 instructions
  against a callable, and 777 against the callable beside `str`. A `regex` carries the
  kind itself.
- `unique()` hashes the items, and looks each up among those before it where one cannot
  be hashed, so a list of dicts grows with its square.

**Key a mapping by a type or by names.**

| Schema, on a dict of ten keys | Instructions a check |
| --- | --- |
| `{str: int}` | 1,747 |
| ten names | 2,690 |
| `{regex("[a-z]+[0-9]"): int}` | 23,000 |
| the same beside a name | 24,800 |
| that one under `lax` | 34,300 |

A key valgebra can spell, a name, a type, or a `str` narrowed by a `size`, keeps the
whole mapping in the walk. A `regex`, a `glob` or an order bound as a key is asked of
each key in Python.

**Tell records apart by a constant of one field.** valgebra reads that field once and
walks the one record it names. So write a rule that a field's constant decides as the
union of a record for each constant. A finished run holds no worker, and another is not
green:

```python
lax(
    union(
        {"finished": True, "workers": 0, "cores": 0},
        {"finished": False, "green": False},
    )
)
```

This checks a finished run in 1,566 instructions and another in 1,649. The same rule as
`ifthen(lax({"finished": True}), lax({"workers": 0, "cores": 0}), lax({"green":
False}))` takes 1,862 and 2,312, since the condition is read once for each branch. The
two agree wherever `finished` is present and a `bool`: the union refuses any other run,
where the `ifthen` reads it as not finished. Keep `ifthen` for a condition that is no
constant, such as the presence of a key.

## How the layer spends little

Each technique is named with the function that owns it, so a change to one is read
against its reason.

**When a schema is translated**

- **A builtin is translated by its class.** `_translate` looks the schema's class up
  before it asks anything else. The questions vtjson's order demands, whether a schema
  carries a hook, a name, metadata or an origin, cannot answer for a `dict`, a `str` or
  `int`, and most of a schema is written in those.
- **A record of plain names is handed over as it is.** `_spelled_as_fields` tells the
  dict whose keys valgebra spells as vtjson does, and such a dict skips the reading of
  each key that clauses, constants and two spellings of one name need. A record of fifty
  fields compiles in 134,000 instructions, and in 1,140,000 by that reading.
- **A class and a constant are handed over as written.** `_arm` gives valgebra `int` or
  `"a"` itself, which it reads for less than a validator of it. `_translate_dict` asks a
  field's class before it calls anything: those fifty fields take 247,000 instructions
  with a validator for each. A string inside `tuple[...]` is a forward reference, so a
  tuple's places are always validators (`tests/test_written_parts.py`).
- **A construct is built once a translation.** A schema names `run_id` or `timestamp` in
  many places, and `_Recursion.built` serves one validator to all of them, one for each
  mode (`test_a_construct_named_in_many_places_is_built_once_a_mode`).
- **What never changes is built once a process.** `_SCALAR` holds the scalar validators.
- **A run of constants is one `Literal`.** `_arm` hands a union its strings as written:
  a union of four compiles in 38,000 instructions, and in 48,400 with a validator for
  each.
- **`Annotated` is written by its two attributes.** Subscripting `typing.Annotated` for
  a new check takes 55,900 instructions, and valgebra reads two attributes of the form.
  `annotated` in `_valgebra_api.py` writes an object holding those two in 2,100, and
  every predicate and every bound goes through it.
- **A name is written when a check asks for it.** A construct is named as vtjson names
  it, by the call that made it, and `_this_construct` composes the name, so a `union` or
  a `ge`, which make no check, pay for none.
- **A signature is read off the code object.** `_takes_one` answers whether one argument
  fills a plain function, where `inspect.signature` builds every parameter.
- **A kind is asked of a tuple of classes.** `isinstance(x, A | B)` builds a union at
  every call before it asks. `_is_key_schema` asks five classes of a key that is neither
  a string nor a class, and `_contents` up to six of a container, each of a tuple: a
  mapping keyed by a `regex` compiles in 81,400 instructions, and in 94,700 asked of a
  union, and the schema written at the call above is validated in 66,700 against 81,900
  (`test_no_kind_is_asked_of_a_union`).
- **A key with no spelling is told before valgebra refuses it.** A `regex`, a `glob` or
  a bound as a key never fits valgebra's dict literal, and `_is_unspelled` knows each by
  what it holds. The mapping keyed by a `regex` compiles in 92,700 instructions when
  valgebra is asked first and refuses it.
- **A length is its two markers.** valgebra iterates `annotated_types.Len` to read its
  bounds, through Python. `_exactly` holds `MinLen` and `MaxLen` for each count, so
  `[int]` compiles in 35,600 instructions, and in 45,800 from a `Len`.

**When `validate` is called**

- **A schema translated for a call is kept.** `_translated_for_a_call` serves a
  translation while each container it read holds the very items it held. The translation
  records the containers as it reads them, so no second walk looks for them, and
  `_unchanged` compares names as two lists and items by `operator.is_` under `map`, with
  no frame of Python's for either. The table keeps the latest 64
  (`tests/test_kept_translations.py`).
- **A compiled schema answers at once.** It is told by its class before the table is
  asked, since no change reaches it.

**When a value is checked**

- **A class is valgebra's own instance check.** vtjson reads a class as `isinstance` and
  nothing more, which is the set `instance_of` builds (`_instance_check`,
  `test_a_dataclass_is_the_instance_check_vtjson_reads`). A dataclass checks in 713
  instructions, where a predicate takes 1,362, and an item of a list of them in 26,
  where a predicate takes 693.
- **A bound is a refinement wherever the two libraries order alike.** `_ordered` and
  `size` build valgebra's bound, and a predicate only for a bound with an order of its own
  or one valgebra refuses, as `nan`.
- **A class and its bounds are one node.** `_meet` writes `intersect(int, ge(0))` as
  `Annotated[int, Ge(0)]`, the same set, which valgebra checks as one node, and a list of
  them by one loop: 56 instructions an item, where a meet of the two takes 80
  (`test_a_class_and_its_bounds_are_one_refinement`).
- **Equal items are one loop.** `fixed_sequence` writes three or more places that hold
  one validator as a list of it under a bound, the same set. Five of `intersect(int,
  ge(0))` check in 1,693 instructions, and in 2,679 place by place. The list compiles in
  5,900 more, which the sixth check repays. Places that hold a builtin class stay
  places, which valgebra reads as fast.
- **A mapping is one native form.** Names, types and a narrowed `str` are the clauses of
  one record (`_translate_clauses`), and which clauses also claim a declared name is
  settled when it is built, so no value pays for the question.
- **Laxness is one catch-all.** valgebra asks a catch-all only of the keys no field
  names, so a lax record frees the rest with a clause over every key. Excluding each
  declared name from that clause asks every other key about all of them: a record of
  ten names checks a value holding ten keys more in 2,688 instructions, where the clause
  excluding the names takes 38,800.
- **A predicate keeps only the part Python must decide.** Where a key is a `regex`,
  `_clauses_beside_the_mapping` leaves the named fields to valgebra. Under one clause
  `_one_clause` leaves it every value too, and `map` asks each key that is no field's
  name with no frame of the layer's. The match itself answers: ten keys take 23,000
  instructions, and 31,800 asked of the validator that holds it.
- **A predicate is the C function where one answers.** `regex` hands valgebra `re`'s own
  method beside the kind `str`, so a match costs no frame of the layer's and a value of
  another kind costs no call.
- **A pattern settles what it can spell.** An IPv4 address checks in 19,100 instructions
  where `ipaddress` reads it, and in 2,622 by `_spells_ipv4`, a pattern of the text
  `ipaddress.IPv4Address` reads and no other. So any other text is asked whether it is
  an IPv6 address alone. `tests/test_address_text.py` holds the pattern to `ipaddress`
  over every octet.
- **What a check asks of itself is settled before it runs.** `_attributes` holds each
  attribute's bound `is_valid`, `glob` its parsed pattern, and `_NUMBER` the classes a
  number has: `int | float` written inside a check builds a union at every value.
- **A dict is told by its class before its ABC.** `isinstance(obj, Mapping)` costs more
  than the question a `keys` or a `one_of` asks, so `_carrying` and `_counted` ask
  `type(obj) is dict` first.
- **A condition is asked once.** `ifthen` with no else-branch is `(not condition) or
  then`, the set `(condition and then) or not condition` is, and a value the condition
  refuses passes at the first question.
- **A refusal is read once.** valgebra works out each attribute of its error when it is
  first asked. `_named` reads the one failure the error lists, for its path and every
  part of its message, so the record above is refused in 28,300 instructions, and in
  42,500 with an attribute asked for each part.
- **Distinct items are told by a set.** `unique` builds one set of the items, and looks
  an item up in a list only where one cannot be hashed (`_all_distinct`).

## Not taken

Each of these would decide some value otherwise than vtjson.

- **valgebra's own pattern for `regex`.** It would spare the call into Python, and it reads
  another dialect: some strings would be admitted by one library and refused by the other.
- **`MultipleOf` for `div`.** It asks the value's `__mod__` alone, where vtjson subtracts
  the remainder first, so a subclass of `int` with arithmetic of its own would be decided
  otherwise.
- **The kind `int` beside `div`.** vtjson asks `isinstance`, which an object answering
  `int` for its `__class__` passes, and valgebra's kind asks for the class itself.
- **A kept schema under a caller's own `wrapper`.** vtjson asks its `__compile__` on every
  call, so its translation is built each time.

Each of these costs more than it saves, or saves it in the wrong place.

- **An attribute record of valgebra's own for `fields` and `protocol`.** The walk checks
  three attributes in 1,368 instructions, where the predicate takes 3,680, and building
  it makes a `Protocol` class, 135,000 instructions at each translation against 78,000
  for the whole construct. Its refusal also names an attribute as an item,
  `object['a']`.
- **A `bool` in place of `re`'s match.** valgebra asks an answer that is no `bool`
  whether it has still to run, as a coroutine has, which takes 300 of the instructions
  an admitted string costs a `regex`. Of five callables that hand over a `bool` and
  carry the construct's name, the best saves 151 on a string the pattern admits, and
  costs 121 on one it refuses and 1,300 to build.
- **One comparison over every container a kept schema holds.** Chaining the items of them
  all spares a call for each container and costs more for each item, so it loses on a
  record with a list in it.

## Honest limits

- These are a single machine class; re-run on your own hardware for absolute
  numbers. The ratios are what travel.
- vtjson's default `validate(schema, obj)` recompiles the schema on every call,
  which is slower still (for the 50-field record, ~220 us per call versus the
  ~11 us compile-once path measured above). The table uses vtjson's compile-once
  path, its best case, to keep the comparison fair. The layer's `validate` keeps
  the translation of a schema nothing changed in place, so its default path pays
  a comparison of the schema's containers beside the walk, not a translation
  ([translation](01-translation.md#a-schema-translated-for-a-call-is-kept)).
- valgebra and vtjson reach the same decision here only for the constructs the
  compatibility layer supports; the differences ledger
  (`03-conformance.md`) records where valgebra deliberately decides
  differently.
- The comparison is the validation step only. It is not a claim that the two are
  interchangeable for every workflow.
