# Contexts and Asset Storage

Freeze tests can be run in different _contexts_. A context defines where and how the assets are stored.

## Built-in Contexts

`pytest-freeze` provides three built-in types of contexts:

1. The [`InRepoFreezeContext`][pytest_freeze.InRepoFreezeContext] stores the assets in a customizable directory within
   the repository.
2. The [`LocalFreezeContext`][pytest_freeze.LocalFreezeContext] stores the assets in a local directory (outside of the
   repository) and stores (version-controlled) files that point to those assets in the repository.
3. The [`S3FreezeContext`][pytest_freeze.S3FreezeContext] stores the assets in an S3 bucket and stores
   (version-controlled) pointer files in the repository.

The local and S3 freeze contexts are useful to store assets that must not be checked in to a repository (e.g., those
that have to remain on specific infrastructure). To use one or multiple contexts, you need to register them with
[`register_context`][pytest_freeze.register_context] in your `pytest_freeze_configure` hook. Note that you must register
at least one context to make use of `pytest-freeze`.

```python
from pathlib import Path

from pytest_freeze import (
    CentralAssetStorage,
    InRepoFreezeContext,
    LocalFreezeContext,
    register_context,
)


def pytest_freeze_configure() -> None:
    storage = CentralAssetStorage(path=Path(__file__).parent / "assets")
    register_context("in-repo", InRepoFreezeContext, storage=storage)
    register_context(
        "local",
        LocalFreezeContext,
        storage=storage,
        local_path=Path("some/local/directory") / "freeze_assets",
    )
```

## Running Tests in a Context

The first registered context automatically becomes the default context. By default, all tests (freeze tests and
non-freeze tests) are only executed in the default context. To execute a test in a different context or
multiple contexts, mark it with the `@pytest.mark.freeze` decorator and specify the context(s) explicitly:

```python
@pytest.mark.freeze(context="local")
def test_local_only(assert_freeze: FreezeAssertion) -> None: ...


@pytest.mark.freeze(context=["in-repo", "local"])
def test_both(assert_freeze: FreezeAssertion) -> None: ...
```

Run pytest with the `--freeze-context <context>` option to specify the context for which tests should be run. If no
context is specified, the default context is used. Note that, if a context other than the default context is specified,
any non-freeze test is skipped as well (since it is inferred to run only for the default context).

Within your test (or other fixtures), you can use the `freeze_context` fixture to request the context in which the test
is currently executed. That way, you can influence the test execution for different contexts.

## Storing Assets and Pointer Files

Assets or pointer files can be stored in two ways:

1. In a central directory (e.g., `assets/freeze/`) using [`CentralAssetStorage`][pytest_freeze.CentralAssetStorage] or
2. In a subdirectory next to each test file using [`TestLocalAssetStorage`][pytest_freeze.TestLocalAssetStorage].

With the `TestLocalAssetStorage`, a test at `tests/foo/test_bar.py` has its assets or pointer files stored in
`tests/foo/_expectation/`. The name of the directory can be customized (default: `_expectation`), but must be a single
directory name. For pointer-based contexts (`LocalFreezeContext` and `S3FreezeContext`), the pointer JSON files are
stored next to the test files, while the actual assets remain in the configured remote location.

!!! note

    If you use [dependencies between tests](dependencies.md), the assets of a test that was not collected in the
    specific pytest execution are searched for in the scan roots of the
    [`TestLocalAssetStorage`][pytest_freeze.TestLocalAssetStorage]. If you want to avoid searching for assets, use
    `CentralAssetStorage`.

### Configuring Asset Storage

The `storage` parameter is required when registering each context. You can reuse the same storage instance across
multiple contexts, or use different storage configurations for each context. If you use several contexts with
`TestLocalAssetStorage`, it is recommended to use different subdirectories.

```python
def pytest_freeze_configure() -> None:
    register_context(
        "in-repo",
        InRepoFreezeContext,
        storage=CentralAssetStorage(path=Path(__file__).parent / "assets"),
    )
    register_context(
        "local",
        LocalFreezeContext,
        storage=TestLocalAssetStorage(subdir="_expectation_local"),
        local_path=Path("some/local/directory") / "freeze_assets",
    )
    register_context(
        "s3",
        S3FreezeContext,
        storage=TestLocalAssetStorage(subdir="_expectation_s3"),
        s3_path="s3://my-bucket/freeze-assets",
    )
```

The `S3FreezeContext` requires `s3fs`. Credentials are resolved by `s3fs` from the usual AWS sources, e.g. environment
variables or `~/.aws/`. To select a profile, set `AWS_PROFILE`.

### Multi-Package Repositories

If the tests live in several directories without a common `conftest.py` (e.g., `packages/*/tests/`), list them in
pytest's `testpaths`. The `TestLocalAssetStorage` can then be initialized anywhere, such as in the
`pytest_freeze_configure` hook of a shared pytest plugin:

```toml
[tool.pytest.ini_options]
testpaths = ["packages/pkg1/tests", "packages/pkg2/tests"]
```

Test IDs must be unique across all `testpaths` (see [below](#customizing-asset-paths) when using `map_test_id_fn`).

### Customizing Asset Paths

By default, `TestLocalAssetStorage` uses the full test ID as the asset name, which can be redundant since the
`_expectation/` directory already sits next to the test file. To produce shorter paths, pass a `map_test_id_fn`
callable. The built-in [`stem_test_id`][pytest_freeze.stem_test_id] helper strips the directory prefix and file
extension:

```python
from pytest_freeze import (
    InRepoFreezeContext,
    TestLocalAssetStorage,
    register_context,
    stem_test_id,
)


def pytest_freeze_configure() -> None:
    register_context(
        "in-repo",
        InRepoFreezeContext,
        storage=TestLocalAssetStorage(map_test_id_fn=stem_test_id),
    )
```

```text
# before: full test ID as asset name
tests/unit/module_foo/_expectation/tests.unit.module_foo.test_bar.py--test_baz/

# after: stem only
tests/unit/module_foo/_expectation/test_bar--test_baz/
```

Custom test IDs (those without `--`) are returned unchanged by `stem_test_id`. You can also provide your own mapping
function with the signature `(str) -> str`. The mapping must be stable over time and should ideally be injective within
a given scan root; otherwise, `TestLocalAssetStorage`'s fallback scan can become ambiguous and previously stored assets
may no longer be found after changing the mapping.
