# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from upath import UPath

    from pytest_freeze._context import FreezeContext
    from pytest_freeze.comparators import Comparator


@dataclass
class FreezeFailureInfo:
    """Information about a freeze assertion failure.

    This dataclass is passed to the ``pytest_freeze_on_failure`` hook when a
    freeze assertion fails.

    Attributes:
        test_id: The ID of the test that failed.
        asset_key: The asset key used in the assertion, or None if not specified.
        value: The actual value that was compared against the frozen asset.
        comparator: The comparator that was used for the comparison. Its
            [`load_asset`][pytest_freeze.Comparator.load_asset] method loads the
            reference value; pass ``prefer_new=False``, since a ``.new`` candidate
            may already have been written when the hook runs.
        src_asset_path: The path to the frozen asset that was compared against.
        freeze_context: The freeze context in which the test is running.
        exception: The exception that was raised during comparison.
    """

    test_id: str
    asset_key: str | None
    value: object
    src_asset_path: UPath
    comparator: Comparator
    freeze_context: FreezeContext
    exception: Exception
