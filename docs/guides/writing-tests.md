# Writing Freeze Tests

A [freeze test](concepts.md#freeze-tests-and-assets) compares values against stored assets through the
`assert_freeze` fixture. For the most simple freeze test, request the fixture in your test function and call it with
the result that you want to compare. The fixture will then

- read the frozen asset,
- select the right [comparator](comparators.md) for the result and
- compare the result against the frozen asset.

The test passes if the result matches the asset, and fails otherwise.

```python
from pytest_freeze import FreezeAssertion


def test_my_function(assert_freeze: FreezeAssertion) -> None:
    result = my_function()
    assert_freeze(result)
```

To create the asset in the first place, accept the `.new` candidate that the first run writes, or run the test with
`--freeze-update` (see [Updating Assets](updating-assets.md)).

## Where Assets Are Stored

Each freeze test stores its assets in a directory named after its [ID](#freeze-test-ids), inside the location
configured by the [asset storage](contexts.md#storing-assets-and-pointer-files). The file name and format within that
directory depend on the comparator that handles the value:

| Value type                                                   | Asset                      |
| ------------------------------------------------------------ | -------------------------- |
| `str`                                                        | `value.txt`                |
| `int`                                                        | `value.txt`                |
| `dict`, `list`                                               | `nested.json`              |
| `pydantic` model                                             | `model.json`               |
| `polars` data or lazy frame                                  | `df.parquet`               |
| `dataframely` `FailureInfo`                                  | `failure.parquet`          |
| `dataframely` collection, `CollectionFailureInfo`, directory | the asset directory itself |

For example, a test `test_report` in `tests/test_report.py` that freezes a dictionary with a `CentralAssetStorage` in
`tests/assets/` produces `tests/assets/tests.test_report.py--test_report/nested.json`.

This layout applies to in-repo contexts. Pointer-based contexts (local, S3) store a pointer file named after the test ID
(e.g. `tests/assets/tests.test_report.py--test_report.json`) in that location instead. The assets themselves are stored
with the same file names in a directory with a random (UUID) name below `local_path` or `s3_path` (see
[Storing Assets and Pointer Files](contexts.md#storing-assets-and-pointer-files)).

## Multiple Assertions per Test

If a single test runs multiple assertions, you have to specify individual keys for the assets using the `asset_key`
keyword argument. Otherwise, assets could overwrite each other.

```python
def test_my_pipeline(assert_freeze: FreezeAssertion) -> None:
    intermediate = first_step()
    assert_freeze(intermediate, asset_key="intermediate")
    assert_freeze(second_step(intermediate), asset_key="result")
```

Each asset key gets its own directory (or pointer file, for pointer-based contexts), with the key appended to the test
ID. Comparators that write a file use the key as its name. If `first_step` returns a string, its asset is stored as
`tests.test_pipeline.py--test_my_pipeline--intermediate/intermediate.txt`. Directory and collection assets use the key
as the name of a subdirectory instead, e.g. `tests.test_pipeline.py--test_my_pipeline--intermediate/intermediate/`.

For some value types, `assert_freeze` accepts additional keyword arguments that control how the value and the asset are
compared. See [Comparators](comparators.md#comparison-options) and the
[`__call__`][pytest_freeze.FreezeAssertion.__call__] overloads for details.

## Asset Metadata

For pointer-based contexts (local, S3), `assert_freeze` accepts a `metadata` dictionary that is stored in the pointer
file alongside the asset location. The reserved key `git` is populated automatically with the current commit SHA and
must not be used.

```python
assert_freeze(result, metadata={"source": "nightly-export"})
```

Metadata is only written together with a new pointer, i.e. when the asset is created or updated. Changing the metadata
of an unchanged asset has no effect unless you run with `--freeze-force`. In-repo contexts have no pointer files and
ignore the metadata with a warning.

## Freeze Test IDs

Each freeze test has an ID. By default, it is derived from the node ID of the test (e.g.
`tests.test_example.py--test_my_function`). If you want to reference a freeze test, you can specify a custom ID in the
`freeze` marker:

```python
@pytest.mark.freeze(id="my_freeze_test")
def test_my_function(assert_freeze: FreezeAssertion) -> None: ...
```

The ID can be used to access a freeze test's asset from other tests (see [Test Dependencies](dependencies.md)). Freeze
test IDs must be unique within each context; tests targeting disjoint contexts may share the same ID.

## Parametrized Freeze Tests

When using `@pytest.mark.parametrize` with freeze tests, you **must** provide explicit IDs for all parameter values
using `pytest.param(..., id="...")`. This ensures that asset paths remain stable and readable, rather than relying on
pytest's auto-generated IDs (like `test_foo[0]`, `test_foo[1]`). The `ids=` argument of `parametrize` is not supported
either. The parameter ID is appended to the default or custom freeze test ID in curly braces, so the example below
stores its assets as `my_parametrized_freeze_test{simple_value}` and `my_parametrized_freeze_test{data_frame}`.

Parameter IDs and custom freeze test IDs must not contain `--` as this is used as a separator in freeze test IDs.

```python
@pytest.mark.freeze(id="my_parametrized_freeze_test")
@pytest.mark.parametrize(
    "x",
    [
        pytest.param(1, id="simple_value"),
        pytest.param(pl.DataFrame({"foo": ["bar"]}), id="data_frame"),
    ],
)
def test_example(x, assert_freeze: FreezeAssertion) -> None:
    assert_freeze(x)
```

## Running Freeze Tests

Freeze tests are run like normal pytest tests. `pytest-freeze` automatically skips tests (freeze tests and non-freeze
tests) that should not run in the current [context](contexts.md#running-tests-in-a-context). To run only freeze tests,
use the `--freeze-only` option. The [Plugin Reference](../reference/plugin.md) lists all options.

By default, failures are _deferred_: the failures of all `assert_freeze` calls in a test are collected and reported
together after the test function completes. This ensures that candidate replacement assets (`.new`) are written for all
mismatching assertions and shows all differences in one run. With `--freeze-no-write-new`, `assert_freeze` fails on
the first mismatch instead. The [Plugin Reference](../reference/plugin.md#deferred-failures) describes how to control
this.
