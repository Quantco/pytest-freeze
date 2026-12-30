# API Reference

This section documents the public Python API of `pytest-freeze`. Most objects can be imported directly from the
`pytest_freeze` package. The exceptions are:

- The built-in comparators, which are imported from their submodules, e.g.
  `from pytest_freeze.comparators.polars import PolarsComparator`. Usually, you don't need to import them, since they
  are selected automatically based on the value type.
- The hooks, which are not imported. Instead, implement a function with the hook's name in a `conftest.py` file or a
  pytest plugin. Their specifications live in `pytest_freeze.hookspecs`.
- The asset inspection utilities, which are imported from `pytest_freeze.assets`.

| Page                                   | Contents                                                                         |
| -------------------------------------- | -------------------------------------------------------------------------------- |
| [Assertions](assertion.md)             | `FreezeAssertion`, `FreezeAssetRef`, `use_freeze_asset`                          |
| [Configuration](configuration.md)      | `register_context`, `register_comparator`                                        |
| [Contexts](contexts.md)                | `FreezeContext`, `InRepoFreezeContext`, `LocalFreezeContext`, `S3FreezeContext`  |
| [Asset Storage](storage.md)            | `AssetStorage`, `CentralAssetStorage`, `TestLocalAssetStorage`, `stem_test_id`   |
| [Comparators](comparators.md)          | `Comparator` and the built-in comparators from `pytest_freeze.comparators.*`     |
| [Failure Information](failure-info.md) | `FreezeFailureInfo`                                                              |
| [Hooks](hooks.md)                      | `pytest_freeze_configure`, `pytest_freeze_on_failure` from `pytest_freeze.hookspecs` |
| [Asset Inspection](assets.md)          | `FreezeAssetPaths`, `freeze_asset_paths` from `pytest_freeze.assets`            |
