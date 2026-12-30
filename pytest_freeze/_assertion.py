# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, TypeVar, overload

import pytest
from upath import UPath

from pytest_freeze._comparator_registry import ComparatorRegistry
from pytest_freeze._context import FreezeContext
from pytest_freeze._deferred_failures import DeferredFreezeFailure
from pytest_freeze._failure_info import FreezeFailureInfo
from pytest_freeze._summary import FreezeAssetEvent, get_summary
from pytest_freeze._utils import join_asset_name
from pytest_freeze.comparators import Comparator

T = TypeVar("T")

if TYPE_CHECKING:  # pragma: no cover
    import dataframely as dy
    import polars as pl
    from pydantic import BaseModel

    S = TypeVar("S", bound=dy.Schema)


class FreezeAssertion:
    """A callable that allows to easily write freeze tests.

    This type should never be initialized by the user. Instead, it should be consumed
    as the ``assert_freeze`` pytest fixture.
    """

    def __init__(
        self,
        test_id: str,
        freeze_context: FreezeContext,
        *,
        write_new: bool = True,
        update: bool = False,
        force: bool = False,
        on_assertion_error: Callable[[DeferredFreezeFailure], None] | None = None,
        config: pytest.Config,
    ) -> None:
        """Create a new freeze assertion helper.

        Args:
            test_id: The ID of the test case.
            freeze_context: The freeze context to use for reading/writing assets.
            write_new: Whether to write `.new`-versions of freeze assets on assertion
                failure (or always if `force` is used). This is the default.
            update: Whether to update freeze assets in-place on assertion failure
                (or always if `force` is used).
            force: Whether to write `.new`-versions of assets or update all
                assets in place even if no changes are detected.
            on_assertion_error: Optional callback invoked when an equality assertion
                fails (i.e. when a freeze mismatch is detected). If provided, the
                mismatch is *not* raised immediately.
            config: The pytest configuration object, used to invoke the
                ``pytest_freeze_on_failure`` hook.
        """
        assert not (update and write_new)

        self.test_id = test_id
        self.freeze_context = freeze_context
        self.update = update
        self.force = force
        self.write_new = write_new
        self._on_assertion_error = on_assertion_error
        self._config = config

        # All asset_keys that were used in this test (for stale asset detection).
        self.used_asset_keys: set[str | None] = set()
        # Mapping from asset_key to target path where new assets were actually written.
        # Uses defaultdict to lazily create paths on first access.
        self.updated_target_paths: defaultdict[str | None, UPath] = defaultdict(
            self.freeze_context.create_freeze_path
        )
        # Custom metadata to store on the pointer for each asset_key, if provided.
        self.pointer_metadata: dict[str | None, dict[str, Any]] = {}
        # Relative paths of unmodified subcomponents of an asset in case of a composite
        # assets per asset_key, if any.
        self.unmodified_relative_paths: defaultdict[str | None, list[UPath]] = (
            defaultdict(list)
        )

    # ------------------------------------ POLARS ------------------------------------ #

    @overload
    def __call__(
        self,
        value: pl.DataFrame | pl.LazyFrame,
        /,
        *,
        primary_key: str | list[str] | None = None,
        check_row_order: bool = False,
        check_dtypes: bool = True,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Update freeze assets or assert equality, depending on the current setting.

        Args:
            value: The data frame to freeze or compare.
            primary_key: The primary key of the data frame.
            check_row_order: Whether to check that row order of the data frame.
            check_dtypes: Whether to check the dtypes of the data frame's columns.
            asset_key: An optional key to identify the asset. This is useful if
                ``assert_freeze`` is called multiple times within the same test.
            metadata: Optional custom metadata to store on the asset pointer. Only
                effective for pointer-based contexts (local/S3). The reserved key
                ``git`` is populated automatically and must not be used.
        """

    @overload
    def __call__(
        self,
        value: dy.DataFrame[S] | dy.LazyFrame[S],
        /,
        *,
        schema: type[S] | None = None,
        check_row_order: bool = False,
        check_dtypes: bool = True,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Update freeze assets or assert equality, depending on the current setting.

        Args:
            value: The data frame to freeze or compare.
            schema: The schema of the data frame.
            check_row_order: Whether to check that row order of the data frame.
            check_dtypes: Whether to check the dtypes of the data frame's columns.
            asset_key: An optional key to identify the asset. This is useful if
                ``assert_freeze`` is called multiple times within the same test.
            metadata: Optional custom metadata to store on the asset pointer. Only
                effective for pointer-based contexts (local/S3). The reserved key
                ``git`` is populated automatically and must not be used.
        """

    # ----------------------------------- PYDANTIC ----------------------------------- #

    @overload
    def __call__(
        self,
        value: BaseModel,
        /,
        *,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
        **model_dump_kwargs: Any,
    ) -> None:
        """Update freeze assets or assert equality, depending on the current setting.

        Args:
            value: The pydantic model to freeze or compare.
            asset_key: An optional key to identify the asset. This is useful if
                ``assert_freeze`` is called multiple times within the same test.
            metadata: Optional custom metadata to store on the asset pointer. Only
                effective for pointer-based contexts (local/S3). The reserved key
                ``git`` is populated automatically and must not be used.
            model_dump_kwargs: Arguments forwarded to ``model_dump`` when comparing
                the model and the asset, e.g. ``exclude`` or ``by_alias``.
        """

    # ------------------------------------ GENERIC ----------------------------------- #

    @overload
    def __call__(
        self,
        value: T,
        /,
        *,
        comparator: Comparator[T],
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Update freeze assets or assert equality, depending on the current setting.

        Args:
            value: The value to freeze or compare.
            comparator: The comparator to use for freezing and comparing the value.
            asset_key: An optional key to identify the asset. This is useful if
                ``assert_freeze`` is called multiple times within the same test.
            metadata: Optional custom metadata to store on the asset pointer. Only
                effective for pointer-based contexts (local/S3). The reserved key
                ``git`` is populated automatically and must not be used.
        """

    @overload
    def __call__(
        self,
        value: Any,
        /,
        *,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Update freeze assets or assert equality, depending on the current setting.

        Args:
            value: The value to freeze or compare.
            asset_key: An optional key to identify the asset. This is useful if
                ``assert_freeze`` is called multiple times within the same test.
            metadata: Optional custom metadata to store on the asset pointer. Only
                effective for pointer-based contexts (local/S3). The reserved key
                ``git`` is populated automatically and must not be used.
        """

    # -------------------------------- IMPLEMENTATION -------------------------------- #

    def __call__(
        self,
        value: Any,
        /,
        *,
        comparator: Comparator | None = None,
        asset_key: str | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        """Update freeze assets or assert equality, depending on the current setting.

        The comparator is selected based on the type of ``value``, unless one is passed
        explicitly. Further keyword arguments are used to create the comparator and
        depend on the value type. They are ignored if ``comparator`` is passed;
        configure the instance instead.

        - Polars data frames: ``primary_key`` or ``schema``, ``check_row_order``,
          ``check_dtypes``.
        - Pydantic models: arguments for ``model_dump``, e.g. ``exclude`` or
          ``by_alias``.

        Args:
            value: The value to freeze or compare.
            comparator: The comparator to use for freezing and comparing the value.
                If not provided, the comparator registered for the type of ``value`` is
                used.
            asset_key: An optional key to identify the asset. This is useful if
                ``assert_freeze`` is called multiple times within the same test.
            metadata: Optional custom metadata to store on the asset pointer. Only
                effective for pointer-based contexts (local/S3). The reserved key
                ``git`` is populated automatically and must not be used.
            primary_key: The primary key of a polars data frame, used to match rows
                when row order is not checked.
            schema: A dataframely schema whose primary key is used like
                ``primary_key``. Mutually exclusive with ``primary_key``.
            check_row_order: Data frames only. Whether to check the row order of the
                data frame.
            check_dtypes: Data frames only. Whether to check the dtypes of the data
                frame's columns.
            **kwargs: Further type-specific arguments used to create the comparator, e.g.
                ``model_dump`` arguments for pydantic models.
        """
        __tracebackhide__ = True

        # Track that this asset_key was used (for stale asset detection).
        self.used_asset_keys.add(asset_key)

        # Record custom pointer metadata for this asset_key (last-writer-wins if
        # ``assert_freeze`` is called multiple times for the same key).
        if metadata is not None:
            self.pointer_metadata[asset_key] = metadata

        comp = ComparatorRegistry.instance().make_comparator(
            value, comparator, **kwargs
        )
        src_asset_path = self._get_src_asset_path(comp, asset_key)

        if self.write_new:
            if src_asset_path is None or not src_asset_path.exists():
                # No source assets exist - write .new and fail
                self._write_asset(comp, value, asset_key)
                msg = (
                    "No freeze assets found. Created `.new` file for review. "
                    "Run `pytest-freeze update` to accept or run pytest with `--freeze-update` to create assets directly."
                )
                if self._on_assertion_error is not None:
                    self._on_assertion_error(
                        DeferredFreezeFailure(
                            asset_path=None, message=msg, asset_key=asset_key
                        )
                    )
                else:
                    pytest.fail(msg)
            else:
                # Execute the assertion. If needed, (force-)write the `.new` assets.
                self._execute_assert(
                    comp,
                    value,
                    src_asset_path=src_asset_path,
                    asset_key=asset_key,
                )
        elif self.update:
            if self.force or src_asset_path is None:
                # Do not run any assertions, just write the new assets
                self._write_asset(comp, value, asset_key)
            else:
                # Run assertions and update (only the necessary) assets
                self._update_asset_if_needed(comp, value, src_asset_path, asset_key)
        else:
            # Assertion only mode (do not write new files or update assets)
            if src_asset_path is None or not src_asset_path.exists():
                pytest.fail(
                    "No freeze assets found. Run pytest with `--freeze-update` to create them."
                )
            self._execute_assert(
                comp, value, src_asset_path=src_asset_path, asset_key=asset_key
            )

    def _execute_assert(
        self,
        comparator: Comparator,
        value: Any,
        *,
        src_asset_path: UPath,
        asset_key: str | None = None,
    ) -> None:
        """Run assertion, optionally writing the new asset on failure or if `force` is
        used.

        Args:
            comparator: The comparator to use.
            value: The value to compare.
            src_asset_path: Path to the source asset to compare against.
            asset_key: An optional key to identify the asset.
        """
        __tracebackhide__ = True

        exc = None
        try:
            comparator.assert_asset_equal(value, src_asset_path)
        except Exception as e:
            exc = e
        finally:
            # If needed, write `.new` asset
            if self.write_new and (exc is not None or self.force):
                self._write_asset(comparator, value, asset_key)
            # If there was an exception, handle it
            if exc is not None:
                self._handle_assertion_failure(
                    exc, value, comparator, src_asset_path, asset_key
                )

    def _handle_assertion_failure(
        self,
        exc: Exception,
        value: Any,
        comparator: Comparator,
        src_asset_path: UPath,
        asset_key: str | None,
    ) -> None:
        """Handle assertion failure: either raise or defer."""
        __tracebackhide__ = True

        # Call the failure hook
        failure_info = FreezeFailureInfo(
            test_id=self.test_id,
            asset_key=asset_key,
            value=value,
            src_asset_path=src_asset_path,
            comparator=comparator,
            freeze_context=self.freeze_context,
            exception=exc,
        )
        self._config.pluginmanager.hook.pytest_freeze_on_failure(
            failure_info=failure_info
        )

        # Record the mismatch on the run summary for the terminal summary section.
        get_summary(self._config).failures.append(
            FreezeAssetEvent(
                test_id=self.test_id,
                asset_key=asset_key,
            )
        )

        if self._on_assertion_error is None:
            # For exceptions that are likely caused by missing or outdated assets,
            # append a hint about updating freeze assets.
            if isinstance(exc, AssertionError | FileNotFoundError):
                hint = (
                    "\n\nThis can be caused by outdated or missing freeze assets. "
                    "Run `pytest-freeze update` to update the freeze assets with existing `.new` assets, "
                    "or run pytest with `--freeze-update` to generate new assets."
                )
                if exc.args:
                    exc.args = (str(exc.args[0]) + hint, *exc.args[1:])
                else:
                    exc.args = (hint.strip(),)
            raise exc

        msg = exc.args[0] if exc.args else None
        self._on_assertion_error(
            DeferredFreezeFailure(
                asset_path=src_asset_path,
                message=str(msg) if msg is not None else None,
            )
        )

    def _write_asset(
        self,
        comparator: Comparator,
        value: Any,
        asset_key: str | None,
    ) -> None:
        target_freeze_path = self.updated_target_paths[asset_key]
        asset_path = join_asset_name(
            target_freeze_path, comparator.asset_name(asset_key)
        )
        comparator.freeze_asset(value, asset_path)

    def _update_asset_if_needed(
        self,
        comparator: Comparator,
        value: Any,
        src_asset_path: UPath,
        asset_key: str | None,
    ) -> None:
        """Update asset only if it differs from source."""
        src_freeze_path = self.freeze_context.freeze_path(self.test_id, asset_key)
        assert src_freeze_path is not None

        target_freeze_path = self.updated_target_paths[asset_key]
        dst_asset_path = join_asset_name(
            target_freeze_path, comparator.asset_name(asset_key)
        )

        update_executed, unmodified_relative_paths = comparator.update_asset_if_needed(
            value, src_path=src_asset_path, dst_path=dst_asset_path
        )

        if update_executed:
            # Composite assets may have been only partially updated, so we need to keep
            # track of the remaining paths that need to be copied from source to target.
            self.unmodified_relative_paths[asset_key].extend(
                (src_asset_path / path).relative_to(src_freeze_path)
                for path in unmodified_relative_paths
            )
        else:
            # No update was needed, clean up the unused target path
            self.freeze_context.delete_freeze_path(target_freeze_path)
            del self.updated_target_paths[asset_key]

    def _get_src_asset_path(
        self, comparator: Comparator, asset_key: str | None
    ) -> UPath | None:
        # Get source freeze path for this asset_key
        src_freeze_path = self.freeze_context.freeze_path(self.test_id, asset_key)
        if src_freeze_path is None:
            return None
        return join_asset_name(src_freeze_path, comparator.asset_name(asset_key))
