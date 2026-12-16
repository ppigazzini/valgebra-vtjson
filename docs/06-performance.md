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
VIRTUAL_ENV=/tmp/bench uv pip install "valgebra==0.0.40" "vtjson==2.3.0" \
  "annotated-types>=0.8" pytest pytest-benchmark
VIRTUAL_ENV=/tmp/bench uv pip install -e . --no-deps
/tmp/bench/bin/python -m pytest benches/bench_vtjson_compare.py \
  -o python_files="bench_*.py" --benchmark-min-rounds=200 \
  --benchmark-columns=mean,stddev --benchmark-sort=name
```

## Baseline

AMD Ryzen 7 PRO 7840U (Zen 4 "Phoenix", a 2023-era mobile part) under WSL2 on
Linux 6.18, CPython 3.15.2 standard build, valgebra 0.0.40 from PyPI, vtjson
2.3.0. Mean and standard deviation over at least two hundred rounds of a single
membership check on a passing value, median of three runs, lower is better:

| Family | valgebra | vtjson | valgebra faster by |
| --- | --- | --- | --- |
| Scalar (`int`) | 28 ns ± 11 ns | 781 ns ± 1.50 us | 28.3x |
| Union (4 arms) | 35 ns ± 12 ns | 1.91 us ± 1.12 us | 55.5x |
| Refinement (bounded int) | 69 ns ± 22 ns | 1.02 us ± 548 ns | 14.7x |
| Nested record + `[str, ...]` | 87 ns ± 35 ns | 3.06 us ± 1.97 us | 35.3x |
| Format (regex) | 197 ns ± 70 ns | 959 ns ± 485 ns | 4.9x |
| Mapping `{str: int}`, 50 entries | 230 ns ± 73 ns | 14.36 us ± 13.59 us | 62.5x |
| Deep nesting (12 levels) | 242 ns ± 92 ns | 6.70 us ± 2.78 us | 27.7x |
| Record, 50 fields | 420 ns ± 653 ns | 11.12 us ± 2.90 us | 26.5x |
| Heterogeneous `{str: int, int: bool}` | 594 ns ± 363 ns | 43.95 us ± 12.87 us | 74.0x |
| `[int, ...]`, 10,000 elements | 14.30 us ± 4.26 us | 1221 us ± 197.41 us | 85.4x |
| Prefix+tail `[str, int, ...]` | 40.82 us ± 12.27 us | 1206 us ± 142.30 us | 29.5x |

valgebra is faster on every family. The spread is wide in relative terms — a
per-round standard deviation of a third is ordinary on a laptop under load — and
the **ratio** is the figure that travels, since both columns are measured in the
same rounds and absorb the same noise.

The gap widens with the number of elements checked: vtjson pays per-element
Python interpreter overhead, while valgebra crosses into Rust once per call and
walks the value there. It widens furthest where the element schema is the same
at every position — a homogeneous `[int, ...]` is one loop over one element
schema, where a prefix and a tail is a machine that reads a different schema at
the front.

The **format** family is the narrowest at 4.9x, and it is the one place the two
libraries run the same engine. A pattern is matched by Python's `re` on both
sides, because the compatibility layer holds itself to `re`'s decisions:
valgebra's native `Regex` is a Rust engine whose dialect differs on patterns
both accept, so adopting it would change which strings a schema admits. The
narrow margin is that choice, not a limit of the walk.

## Writing a schema that is cheap to check

A value is checked by valgebra's walk, in Rust, except where the layer asks
vtjson's question in Python. So a schema is cheap where no construct in it is a
predicate, and where it is translated once. Each count is the instructions of one
call under `valgrind --tool=cachegrind`, on CPython 3.15.2 and valgebra 0.0.40, the
difference of 1,200 calls and 200 divided by a thousand, with one hash seed and no
address randomization. They move with the interpreter and the release, so read them
against each other.

**Hold the schema.** For a record of an integer, a string and a list of strings:

| Call | Instructions |
| --- | --- |
| `compile(schema)` | 141,000 |
| `.is_valid(value)` on the compiled schema | 1,573 |
| `validate(compiled, value)` | 7,714 |
| `validate(schema, value)`, one `schema` held by the caller | 22,978 |
| `validate({...}, value)`, the schema written at the call | 213,000 |

`validate` keeps the translation of a schema it was handed before, by its identity. A
literal written at each call is a new object each time, so it is translated, and read
for its changeable parts, on every one.

**Choose the construct the walk reads.**

| Schema | Value | Instructions a check |
| --- | --- | --- |
| `union("a", "b", "c", "d")` | `"d"` | 853 |
| `intersect(int, ge(0))` | `5` | 1,184 |
| `intersect([int, ...], size(1, 10))` | three integers | 1,439 |
| `intersect(int, lambda x: x >= 0)` | `5` | 1,976 |
| `div(3)` | `6` | 1,928 |
| `regex("[a-z]+")` | `"abc"` | 3,460 |
| `unique()` | ten integers | 5,356 |
| `unique()` | ten dicts | 50,549 |
| `email()` | `"a@b.com"` | 144,799 |

- A bound written in a builtin number is valgebra's own (`gt`, `ge`, `lt`, `le`,
  `interval`, `size`). One in a subclass of a number is asked by its own comparison, in
  Python, as vtjson asks it.
- A callable, `div`, `close_to`, `regex`, `glob` and the formats are Python for each
  value: a callable costs a frame, a `regex` a match of Python's `re`, and `email` its
  package. A kind beside one is asked first: the integer `5` costs 1,719 instructions
  against `regex("[a-z]+")`, and 856 against `intersect(str, regex("[a-z]+"))`.
- `unique()` hashes the items, and compares each pair where one cannot be hashed, so a
  list of dicts grows with its square.

**Key a mapping by a type or by names.**

| Schema, on a dict of ten keys | Instructions a check |
| --- | --- |
| `{str: int}` | 1,925 |
| ten names | 2,921 |
| `{regex("[a-z]+[0-9]"): int}` | 86,562 |

A key valgebra can spell, a name, a type, or a `str` narrowed by a `size`, keeps the
whole mapping in the walk. A `regex`, a `glob` or an order bound as a key makes it a
predicate that runs each clause for each key.

## How the layer spends little

- **A schema translated for a call is kept.** `_translated_for_a_call` in
  `vtjson_compat/_translate.py` serves a translation while each part a caller may change
  in place holds what it held, which is one comparison a part where a translation builds
  every node. fishtest's run schema takes 49 us a call, where translating it each time
  took 1,587 and vtjson takes 1,617 (CPython 3.15, one core). `_changeable_parts` lists a
  schema's parts once, when it is kept, and the table keeps the latest 64
  (`tests/test_kept_translations.py`).
- **A class is valgebra's own instance check.** vtjson reads a class as `isinstance` and
  nothing more, which is the set `instance_of` builds (`_instance_check`,
  `test_a_dataclass_is_the_instance_check_vtjson_reads`). A dataclass checks in 36 ns where
  a predicate took 68, and an item of a list of them in 1.4 ns where it took 33 (CPython
  3.14).
- **A bound is a refinement wherever the two libraries order alike.** `_ordered` and
  `size` build valgebra's bound, and a predicate only for a bound with an order of its own
  or one valgebra refuses, as `nan`.
- **A mapping is one native form.** Names, types and a narrowed `str` are the clauses of
  one record (`_translate_dict`), and which clauses also claim a declared name is settled
  when it is built, so no value pays for the question.
- **Distinct items are told by a set.** `unique` builds one set of the items, and compares
  pairs only where an item cannot be hashed (`_all_distinct`).

## Not taken

Each would be cheaper, and would decide some value otherwise than vtjson.

- **valgebra's own pattern for `regex`.** It would spare the call into Python, and it reads
  another dialect: some strings would be admitted by one library and refused by the other.
- **`MultipleOf` for `div`.** It asks the value's `__mod__` alone, where vtjson subtracts
  the remainder first, so a subclass of `int` with arithmetic of its own would be decided
  otherwise.
- **A kept schema under a caller's own `wrapper`.** vtjson asks its `__compile__` on every
  call, so its translation is built each time.

## Honest limits

- These are a single machine class; re-run on your own hardware for absolute
  numbers. The ratios are what travel.
- vtjson's default `validate(schema, obj)` recompiles the schema on every call,
  which is slower still (for the 50-field record, ~200 us per call versus the
  ~11 us compile-once path measured above). The table uses vtjson's compile-once
  path, its best case, to keep the comparison fair. The layer's `validate` keeps
  the translation of a schema nothing changed in place, so its default path pays
  a read of the schema's changeable parts beside the walk, not a translation
  ([translation](01-translation.md#a-schema-translated-for-a-call-is-kept)).
- valgebra and vtjson reach the same decision here only for the constructs the
  compatibility layer supports; the differences ledger
  (`03-conformance.md`) records where valgebra deliberately decides
  differently.
- The comparison is the validation step only. It is not a claim that the two are
  interchangeable for every workflow.
