# Concepts

This page introduces the terms used throughout the documentation. The individual guides cover each of them in detail.

## Freeze Tests and Assets

A _freeze test_ is a test that compares the output of some code against a stored _asset_ instead of an expected value
written in the test. The test fails if the output differs from the asset, or if there is no asset yet. In both cases,
the output is written as a candidate next to the asset by default. The asset is created or updated by accepting the
candidate or by running with `--freeze-update` (see [Updating Assets](updating-assets.md)).

Freeze tests complement unit tests: they avoid the need to construct the expected output by hand, and comparing an
updated asset against its previous version shows the impact of a code change.

Freeze tests request the `assert_freeze` fixture and call it with the value to compare. Any test that requests this
fixture (or the `freeze_update` fixture) counts as a freeze test, which matters for options like `--freeze-only` and
`--freeze-update` that only run freeze tests:

```python
from pytest_freeze import FreezeAssertion


def test_my_function(assert_freeze: FreezeAssertion) -> None:
    assert_freeze(my_function())
```

## Freeze Test IDs and Asset Keys

Each freeze test has an _ID_ that determines where its assets are stored. By default, it is derived from the pytest node
ID (e.g. `tests.test_example.py--test_my_function`), but it can be set explicitly with `@pytest.mark.freeze(id=...)`.
A test that calls `assert_freeze` multiple times distinguishes its assets with an _asset key_. See
[Writing Freeze Tests](writing-tests.md#where-assets-are-stored).

## Comparators

A [`Comparator`][pytest_freeze.Comparator] knows how to write a value of a specific type as an asset, how to read it
back, and how to compare a value against it. `assert_freeze` picks the comparator based on the type of the value. Data
frames are, for example, stored as Parquet files and compared with [diffly](https://github.com/Quantco/diffly). See
[Comparators](comparators.md).

## Contexts

A _context_ defines where assets are stored. Contexts are registered by name in the `pytest_freeze_configure` hook, and
each freeze test runs in one or more contexts. There are two kinds of built-in contexts:

- **In-repo:** The [`InRepoFreezeContext`][pytest_freeze.InRepoFreezeContext] stores assets directly in the repository.
  Changes to assets show up in the diff of a pull request.
- **Pointer-based:** The [`LocalFreezeContext`][pytest_freeze.LocalFreezeContext] and
  [`S3FreezeContext`][pytest_freeze.S3FreezeContext] store assets outside the repository, in a local directory or an S3
  bucket. The repository only contains small JSON _pointer files_ that reference the asset location. This is useful for
  large assets or assets that must not be committed. Each update writes the assets to a new location and updates the
  pointer, so assets referenced by other branches are never overwritten.

## Asset Storage

The _asset storage_ defines where in the repository a context places its assets (in-repo) or pointer files
(pointer-based): either in one central directory ([`CentralAssetStorage`][pytest_freeze.CentralAssetStorage]) or in a
subdirectory next to each test file ([`TestLocalAssetStorage`][pytest_freeze.TestLocalAssetStorage]). See
[Contexts and Asset Storage](contexts.md).

## Candidate Assets and Updates

When a freeze test fails, `pytest-freeze` writes a _candidate_ asset with a `.new` suffix next to the stored one (for
pointer-based contexts, a `.json.new` pointer file). Candidates can be reviewed and then accepted with
`pytest-freeze update`. Alternatively, `pytest --freeze-update` updates the stored assets in place. Either way, only
assets whose comparison fails are rewritten; `--freeze-update` additionally deletes stale assets that are no longer
used. See [Updating Assets](updating-assets.md).

## Dependencies

A test can read the asset of another freeze test, e.g. to use the output of one pipeline step as the input of the next.
Declaring these dependencies lets `pytest-freeze` order the tests so that a single run updates all assets consistently.
See [Test Dependencies](dependencies.md).
