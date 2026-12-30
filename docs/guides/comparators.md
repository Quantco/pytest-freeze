# Comparators

`pytest-freeze` uses [`Comparator`][pytest_freeze.Comparator]s to compare the result of a freeze test with the frozen
asset as well as to write the result to the desired location to freeze new assets.

## Built-in Comparators

`assert_freeze` tries to find a suitable comparator using the type of the result. To this end, `pytest-freeze` comes
with a set of predefined comparators for the following types:

- `polars.DataFrame` and `polars.LazyFrame`,
- `dataframely` `DataFrame`s and `LazyFrame`s with schemas,
- `dataframely` `Collection`s and `FailureInfo` objects, as well as
  [`CollectionFailureInfo`][pytest_freeze.comparators.failure_info.CollectionFailureInfo] objects that bundle the
  failure infos of a collection's members,
- `pydantic` `BaseModel` objects,
- (nested) `dict`s and `list`s (including those containing `pydantic` `BaseModel` instances, which are converted to
  their JSON representation via `model_dump(mode="json")` before freezing and comparison),
- strings,
- integers,
- directories (referenced via `pathlib.Path` or `upath.UPath`).

Comparators that work with `polars` or `dataframely` require the optional `diffly` dependency to be installed (see
[Installation](installation.md#optional-dependencies)). The
[API reference](../reference/api/comparators.md#built-in-comparators) documents all built-in comparators, and
[Writing Freeze Tests](writing-tests.md#where-assets-are-stored) lists the asset file each of them writes.

## Comparison Options

For some value types, `assert_freeze` can be called with special keyword arguments that control how the value and the
asset are compared:

1. For `polars` data and lazy frames:
    - `primary_key` identifies matching rows in the value and the asset and is stored in the parquet metadata.
    - `schema` is an alternative to `primary_key` for `dataframely`-typed frames: pass the `dataframely` schema to use
      its primary key. Only the primary key is stored in the parquet metadata. `schema` and `primary_key` cannot be
      combined.
    - `check_row_order` (default `False`) also requires the rows to be in the same order. In this case, rows are
      compared by position and `primary_key` and `schema` are ignored.
    - `check_dtypes` (default `True`) requires the column dtypes to match.
2. For `pydantic` models: All keyword arguments are forwarded to `model_dump` during comparison. Common options include
   `exclude` (fields to exclude from comparison), `by_alias`, and `exclude_defaults`.

```python
assert_freeze(df, primary_key="id", check_dtypes=False)
assert_freeze(MySchema.validate(df), schema=MySchema)
assert_freeze(model, exclude={"created_at"})
```

Numeric columns of data frames are compared with small default tolerances, so tiny floating point differences do not
cause failures. The tolerances cannot be configured.

When you pass `comparator=...` explicitly, all other comparison options are ignored. Configure the comparator instance
instead, e.g. `comparator=PolarsComparator(primary_key=["id"])`. See the
[`__call__`][pytest_freeze.FreezeAssertion.__call__] overloads for all options.

### Comparing Directories

Directories are compared file by file: text files by content, binary files byte by byte. To accept known
differences, pass a configured [`DirectoryComparator`][pytest_freeze.comparators.directory.DirectoryComparator]:
`replacers` rewrite text file contents (e.g. timestamps) before the comparison, and `expected_missing_files` and
`expected_added_files` are glob patterns for files that may be absent from or added to the value.

```python
from pytest_freeze.comparators.directory import DirectoryComparator

assert_freeze(
    output_dir, comparator=DirectoryComparator(expected_added_files={"*.log"})
)
```

### Comparing Collection Filter Failures

The failure infos returned by filtering a `dataframely` collection are a plain dictionary. To compare them, wrap them
in a [`CollectionFailureInfo`][pytest_freeze.comparators.failure_info.CollectionFailureInfo] together with the
collection type:

```python
from pytest_freeze.comparators.failure_info import CollectionFailureInfo

result = MyCollection.filter(data)
assert_freeze(CollectionFailureInfo(MyCollection, result.failure))
```

### Customizing Diff Output

Diffly-backed comparators expose `percentage_decimals` (default: `4`) and `top_k` (default: `0`) class variables.
Override them in a subclass to customize percentage formatting and the number of most frequent changes shown per column
for Polars frames, dataframely collections, or failure info objects. A `top_k` of `0` hides column change examples.

!!! warning

    Only set `top_k` above zero if the contained data is non-sensitive, since actual values appear in assertion output.

```python
from pytest_freeze.comparators.polars import PolarsComparator


class CustomPolarsComparator(PolarsComparator):
    percentage_decimals = 2
    top_k = 3
```

Use the subclass as a custom comparator or register it with `register_comparator`, as described below. Since the
built-in `PolarsComparator` is registered for both `pl.DataFrame` and `pl.LazyFrame`, register the subclass for both
types.

## Custom Comparators

If you want to compare a type that is not supported by the predefined comparators, you can define a custom comparator
in your project. To this end, subclass [`Comparator`][pytest_freeze.Comparator] or one of the existing comparators and
implement or override the desired methods. A custom comparator must implement `_load_asset` (read an asset),
`freeze_asset` (write an asset) and `assert_asset_equal` (compare a value against an asset). Override `asset_name` to
choose the file name of the asset within the test's asset directory; return `None` if the asset is the directory
itself.

```python
import dataclasses
import json
from typing import Self

from upath import UPath

from pytest_freeze import Comparator


@dataclasses.dataclass
class MyCustomDataClass:
    some_integer: int
    some_string: str

    def write_json(self, path: UPath) -> None:
        with path.open("w") as f:
            json.dump(dataclasses.asdict(self), f)

    @classmethod
    def read_json(cls, path: UPath) -> Self:
        with path.open("r") as f:
            data = json.load(f)
        return cls(**data)


class MyCustomComparator(Comparator[MyCustomDataClass]):
    """Comparator for MyCustomDataClass objects."""

    @classmethod
    def _load_asset(
        cls, path: UPath, *, value_class: type[MyCustomDataClass] | None = None
    ) -> MyCustomDataClass:
        return MyCustomDataClass.read_json(path)

    @classmethod
    def asset_name(cls, asset_key: str | None = None) -> str | None:
        return f"{asset_key}.json" if asset_key is not None else "value.json"

    def freeze_asset(self, value: MyCustomDataClass, path: UPath) -> None:
        value.write_json(path)

    def assert_asset_equal(self, value: MyCustomDataClass, path: UPath) -> None:
        __tracebackhide__ = True  # Hide traceback for this method
        frozen = self._load_asset(path)
        assert frozen == value
```

You can then use your comparator in the freeze assertion directly:

```python
assert_freeze(result, comparator=MyCustomComparator())
```

Alternatively, you can register your comparator globally in your `pytest_freeze_configure` implementation with
[`register_comparator`][pytest_freeze.register_comparator]. It is then used automatically in all assertions where it
matches the value that is compared.

```python
from pytest_freeze import register_comparator


def pytest_freeze_configure() -> None:
    ...
    register_comparator(MyCustomDataClass, MyCustomComparator)
```
