# Investigating Failures

## Reading a Failure

A failing freeze test reports all mismatching assets of the test together. For each asset, it shows the path of the
stored asset and the difference between the actual value and the stored asset. The format of the difference depends on
the [comparator](comparators.md): Plain assertions (strings, integers, dictionaries, lists and `pydantic` models) show
the actual value on the left. Data frames, `dataframely` collections and failure info objects show a `diffly` summary
instead, or the `polars` assertion output for data frames compared with `check_row_order=True`. Both treat the stored
asset as the left side.

```console
_________________________________ test_report __________________________________
Freeze test differences found in 1 file.
- /path/to/project/tests/assets/tests.test_report.py--test_report/nested.json

/path/to/project/tests/assets/tests.test_report.py--test_report/nested.json:
assert {'orders': 3, 'customers': 5} == {'orders': 3, 'customers': 2}

  Omitting 1 identical items, use -vv to show
  Differing items:
  {'customers': 5} != {'customers': 2}
  Use -v to get more diff
================================ freeze summary ================================
Wrote 1 `.new` candidate asset(s) for review:
  tests.test_report.py--test_report
Run `pytest-freeze update` to accept the `.new` files
Detected 1 freeze mismatch(es):
  tests.test_report.py--test_report
```

At the end of the run, the _freeze summary_ lists the candidates that were written, the assets that were created or
updated, stale assets that were found or deleted, and all mismatches. The candidates are written next to the stored
assets (here `nested.json.new`), so you can also compare them with a diff tool of your choice. See
[Updating Assets](updating-assets.md) for how to accept them.

## Debugging Freeze Failures Interactively

When a data frame (unless compared with `check_row_order=True`), collection or failure info freeze assertion fails, the
raised exception carries the underlying
[`diffly`](https://github.com/Quantco/diffly) comparison object. You can use it to interactively debug the failure. For
instance, running pytest with `--pdb --freeze-no-defer-failures` drops you into a debugger in the failing test, where
you can reach the exception via the `$_exception` convenience variable (requires Python >= 3.12).
`--freeze-no-defer-failures` is required because [deferred failures](writing-tests.md#running-freeze-tests), which are
active by default, replace the original exception with a single failure at the end of the test.

```pycon
(Pdb) cmp = $_exception.comparison            # for collections: $_exception.comparisons[member]
(Pdb) cmp.summary()
```

## Reacting to Failures with a Hook

The [`pytest_freeze_on_failure`][pytest_freeze.hookspecs.pytest_freeze_on_failure] hook is called whenever a freeze
assertion fails (i.e., when a mismatch is detected between the actual value and the frozen asset). It is invoked
regardless of whether the failure is raised immediately or deferred via `--freeze-defer-failures`.

The hook receives a [`FreezeFailureInfo`][pytest_freeze.FreezeFailureInfo] containing all information about the
failure, such as the test ID, the asset key, the compared value, the comparator, the path to the frozen asset, the
freeze context and the raised exception. This is useful for custom logging or reporting of freeze test failures, or for
custom cleanup or side effects when tests fail.

Implement the hook in your `conftest.py`:

```python
from pytest_freeze import FreezeFailureInfo


def pytest_freeze_on_failure(failure_info: FreezeFailureInfo) -> None:
    print(
        f"Freeze test '{failure_info.test_id}' with asset key "
        f"'{failure_info.asset_key}' failed!"
    )
```

## Investigating Assets from Python

For pointer-based contexts, use [`freeze_asset_paths`][pytest_freeze.assets.freeze_asset_paths] to find the stored
assets for a test on a base branch and in your current working tree without running pytest:

```python
from pytest_freeze.assets import FreezeAssetPaths, freeze_asset_paths

# Use the same configured LocalFreezeContext or S3FreezeContext as your tests.
paths: FreezeAssetPaths = freeze_asset_paths(
    "tests.test_example.py--test_example",
    context,
    base_branch="main",
    # asset_key="result",  # Optional: select a particular asset.
)
print(paths.base)
print(paths.current)
```

Pass the [freeze test ID](writing-tests.md#freeze-test-ids), such as `tests.test_example.py--test_example`, or the
custom ID configured with `@pytest.mark.freeze(id=...)`.

Run this from within the Git repository containing your pointer files. The base defaults to `main`; you can also pass
another branch, tag, or commit SHA. Each path is a `UPath`, or `None` when its pointer is absent. Invalid refs and
Git/LFS failures raise errors.

`current` uses the regular working-tree pointer, including uncommitted changes. It ignores pending `.json.new`
candidate pointers. The helper only resolves paths; load and compare the assets separately. `InRepoFreezeContext` is
not supported because it does not use pointer files.
