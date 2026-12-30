# Comparators

::: pytest_freeze.Comparator
    options:
      filters:
        - "!^_"
        - "^__init__$"
        - "^_load_asset$"

## Built-in Comparators

The following comparators ship with `pytest-freeze`. They are used automatically for the respective types, unless a
different comparator is registered via [`register_comparator`][pytest_freeze.register_comparator]. Some of them require
optional dependencies to be installed.

::: pytest_freeze.comparators.string.StringComparator

::: pytest_freeze.comparators.integer.IntegerComparator

::: pytest_freeze.comparators.directory.DirectoryComparator

::: pytest_freeze.comparators.nested.NestedTypeComparator

::: pytest_freeze.comparators.polars.PolarsComparator

::: pytest_freeze.comparators.pydantic.PydanticComparator

::: pytest_freeze.comparators.collection.CollectionComparator
    options:
      show_bases: false
      filters:
        - "!^_"
        - "!^component_iterator$"
        - "!^update_asset_if_needed$"

::: pytest_freeze.comparators.failure_info.FailureInfoComparator

::: pytest_freeze.comparators.failure_info.CollectionFailureInfoComparator

::: pytest_freeze.comparators.failure_info.CollectionFailureInfo
