# Installation

Add `pytest-freeze` to your project:

```bash
pixi add pytest-freeze
# or
pip install pytest-freeze
```

The plugin registers itself with pytest automatically through its `pytest11` entry point. No `-p` option or
`pytest_plugins` entry is required.

## Optional Dependencies

The `pytest-freeze` command line interface (`update`, `prune` and `compare`) requires `typer` and `tqdm`. Install
them with the `cli` extra:

```bash
pip install "pytest-freeze[cli]"
```

Some features require additional packages, which `pytest-freeze` does not install for you:

| Package       | Enables                                                                                                  |
| ------------- | -------------------------------------------------------------------------------------------------------- |
| `polars`      | Comparing `polars.DataFrame` and `polars.LazyFrame` values.                                              |
| `diffly`      | Rich data frame diffs. Required by all comparators that work with `polars` or `dataframely`.             |
| `dataframely` | Comparing `dataframely` collections and `FailureInfo` objects, and schema-aware data frames.             |
| `pydantic`    | Comparing `pydantic` models.                                                                             |
| `s3fs`        | Assets in S3: the [`S3FreezeContext`][pytest_freeze.S3FreezeContext], `prune` and `compare local`.       |
| `git-lfs`     | Reading LFS-tracked pointer files from other branches in `pytest-freeze prune` and `freeze_asset_paths`. |

Comparators whose dependencies are missing are not registered, so `pytest-freeze` works without any of them. The
[`pytest-freeze compare`](ci.md#summarizing-asset-changes-with-pytest-freeze-compare) command requires `polars` and
`diffly`. `pytest-freeze prune` and [`freeze_asset_paths`][pytest_freeze.assets.freeze_asset_paths] require `git`.

## Configuration

Before writing the first freeze test, register at least one _context_ in the `pytest_freeze_configure` hook of the
`conftest.py` in your tests' root directory. The context defines where assets are stored. The following configuration
stores all assets as plain files in `tests/assets/`:

```python
# tests/conftest.py
from pathlib import Path

from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, register_context


def pytest_freeze_configure() -> None:
    register_context(
        "in-repo",
        InRepoFreezeContext,
        storage=CentralAssetStorage(path=Path(__file__).parent / "assets"),
    )
```

[Concepts](concepts.md) explains contexts and asset storage, and [Contexts and Asset Storage](contexts.md) lists all
available options.

## Compatibility with Other Plugins

`pytest-freeze` reorders the collected tests so that
[tests that depend on other freeze tests](dependencies.md) run after them:

- Running tests in parallel with `pytest-xdist` is not tested. Since the dependency order is not preserved across
  workers, do not use it for runs that update assets of dependent tests.
- Test selection with `-k`, `--lf` or similar options works, but dependencies outside the selection are not updated
  (see [Partial Test Runs](dependencies.md#partial-test-runs)).
