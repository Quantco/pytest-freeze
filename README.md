# pytest-freeze

[![CI](https://img.shields.io/github/actions/workflow/status/quantco/pytest-freeze/ci.yml?style=flat-square&branch=main)](https://github.com/quantco/pytest-freeze/actions/workflows/ci.yml)
[![conda-forge](https://img.shields.io/conda/vn/conda-forge/pytest-freeze?logoColor=white&logo=conda-forge&style=flat-square)](https://prefix.dev/channels/conda-forge/packages/pytest-freeze)
[![pypi-version](https://img.shields.io/pypi/v/pytest-freeze.svg?logo=pypi&logoColor=white&style=flat-square)](https://pypi.org/project/pytest-freeze)
[![python-version](https://img.shields.io/pypi/pyversions/pytest-freeze?logoColor=white&logo=python&style=flat-square)](https://pypi.org/project/pytest-freeze)
[![codecov](https://codecov.io/gh/Quantco/pytest-freeze/graph/badge.svg?token=UP28p0qA5i)](https://codecov.io/gh/Quantco/pytest-freeze)

`pytest-freeze` is a pytest plugin to simplify writing _freeze tests_.

Freeze tests generally complement unit tests by preventing the need to manually construct the expected output. Instead,
freeze tests store _assets_ in the repository (either directly or as a pointer to remote storage) that represent a
test's current output. At assertion time, the freeze test then checks whether the output of a function matches the
stored assets. When the function's logic is updated, the stored asset needs to be updated.

Hence, on the one hand, freeze tests are a convenient tool to set up tests which assure that the output of a function
does not change. On the other hand, comparing updated freeze assets to their previous version allows to understand the
impact of code changes easily.

`pytest-freeze` is all about making it as convenient as possible for pytest users to write freeze tests and update the
assets.

## Core Features

- Freeze assets can be stored in the repository or outside of it, without any overhead in the tests.
- When updating freeze assets, only the assets whose content changed are rewritten. This minimizes the number of
  changes and merge conflicts.
- Freeze tests can depend on each other, and updates are guaranteed to respect the dependencies in a single pass.

## Quick Start

1. Add `pytest-freeze` to your project:

   ```bash
   pixi add pytest-freeze
   # or
   pip install pytest-freeze
   ```

2. Implement the `pytest_freeze_configure` hook in the `conftest.py` in your tests' root directory, configure where
   assets should be stored, and register a context:

   ```python
   from pathlib import Path

   from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, register_context


   def pytest_freeze_configure() -> None:
       register_context(
           "in-repo",
           InRepoFreezeContext,
           storage=CentralAssetStorage(path=Path(__file__).parent / "assets"),
       )
   ```

3. Write a freeze test by requesting the `assert_freeze` fixture:

   ```python
   from pytest_freeze import FreezeAssertion


   def test_my_freeze_test(assert_freeze: FreezeAssertion) -> None:
       result = logic_to_test()
       assert_freeze(result)
   ```

4. Initialize your freeze assets by running

   ```bash
   pytest --freeze-update
   ```

The [quick start in the documentation](https://pytest-freeze.readthedocs.io/en/latest/) walks
through these steps in more detail.

## Documentation

The [documentation](https://pytest-freeze.readthedocs.io/en/latest/) contains a
[user guide](https://pytest-freeze.readthedocs.io/en/latest/guides/concepts/) and the
[API reference](https://pytest-freeze.readthedocs.io/en/latest/reference/api/).
