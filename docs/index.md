# pytest-freeze

`pytest-freeze` is a pytest plugin to simplify writing _freeze tests_.

Freeze tests generally complement unit tests by preventing the need to manually construct the expected output. Instead,
freeze tests store _assets_ in the repository (either directly or as a pointer to remote storage) that represent a
test's current output. At assertion time, the freeze test then checks whether the output of a function matches the
stored assets. When the function's logic is updated, the stored asset needs to be updated.

Hence, on the one hand, freeze tests are a convenient tool to set up tests which assure that the output of a function
does not change. On the other hand, comparing updated freeze assets to their previous version allows to understand the
impact of code changes easily.

## Core Features

- Freeze assets can be stored in the repository or outside of it, without any overhead in the tests.
- When updating freeze assets, only the assets whose content changed are rewritten. This minimizes the number of
  changes and merge conflicts.
- Freeze tests can depend on each other, and updates are guaranteed to respect the dependencies in a single pass.
- Built-in support for data frames, `dataframely` collections, `pydantic` models, nested data structures and
  directories, with rich diffs on failure.

## Quick Start

Add `pytest-freeze` to your project (see [Installation](guides/installation.md) for optional dependencies):

```bash
pixi add pytest-freeze
```

Tell `pytest-freeze` where to store assets. To do so, register a _context_ in the `pytest_freeze_configure` hook of the
`conftest.py` in your tests' root directory. The following configuration stores all assets as plain files in
`tests/assets/`:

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

Then write a freeze test by requesting the `assert_freeze` fixture and calling it with the value to compare:

```python
# tests/test_report.py
from pytest_freeze import FreezeAssertion


def build_report() -> dict[str, int]:
    return {"orders": 3, "customers": 2}


def test_report(assert_freeze: FreezeAssertion) -> None:
    assert_freeze(build_report())
```

### First Run

Since there is no asset yet, the first run fails and writes the current output as a _candidate_ asset with a `.new`
suffix:

```console
$ pytest
...
_________________________________ test_report __________________________________
Freeze test differences found in 1 file.
- (new asset)

(new asset):
No freeze assets found. Created `.new` file for review. Run `pytest-freeze update` to accept or run pytest with `--freeze-update` to create assets directly.
================================ freeze summary ================================
Wrote 1 `.new` candidate asset(s) for review:
  tests.test_report.py--test_report
Run `pytest-freeze update` to accept the `.new` files
```

Review the candidate and accept it by replacing all assets in `tests/` with their candidates:

```console
$ pytest-freeze update tests
Updated tests/assets/tests.test_report.py--test_report/nested.json
```

Each freeze test gets its own directory in `tests/assets/`, named after the test. The file name and format depend on
the type of the value, e.g. `nested.json` for dictionaries:

```text
tests/
├── assets/
│   └── tests.test_report.py--test_report/
│       └── nested.json
├── conftest.py
└── test_report.py
```

Commit the assets together with your code. Candidate files are only meant for review, so add `*.new` to your
`.gitignore`.

### Detecting Changes

From now on, `pytest` passes as long as `build_report()` returns the same value. If the output changes, the test fails
and shows the difference between the actual value (left) and the stored asset (right). A new candidate is written for
review again:

```console
$ pytest
...
assert {'orders': 3, 'customers': 5} == {'orders': 3, 'customers': 2}

  Omitting 1 identical items, use -vv to show
  Differing items:
  {'customers': 5} != {'customers': 2}
```

If the change is intended, accept it with `pytest-freeze update tests`, or skip the review step and update all assets in
place with `pytest --freeze-update`. See [Updating Assets](guides/updating-assets.md).

## Next Steps

- [Concepts](guides/concepts.md) introduces the terms used throughout the documentation.
- The [User Guide](guides/writing-tests.md) covers writing tests, comparators, contexts, updating assets and more.
- The [Plugin Reference](reference/plugin.md) and [CLI Reference](reference/cli.md) list all command line options.
- The [Python API Reference](reference/api/index.md) documents all public objects.
- The [release notes](https://github.com/Quantco/pytest-freeze/releases) list the changes in each version.
