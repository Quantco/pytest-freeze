# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import warnings as _warnings
from importlib import metadata as _metadata

import pytest

# Register assertion rewriting for all comparators to ensure that pytest will generate
# nice outputs for basic python assertions (like `assert value == expected`).
# This must happen before comparators are imported, so it
# cannot be moved to plugin.py: by the time plugin.py is executed, __init__.py has
# already imported the comparators, making any later register_assert_rewrite call a no-op.
# See https://docs.pytest.org/en/stable/how-to/writing_plugins.html#assertion-rewriting
pytest.register_assert_rewrite("pytest_freeze.comparators")

try:
    __version__ = _metadata.version(__name__)
except _metadata.PackageNotFoundError as e:  # pragma: no cover
    _warnings.warn(f"Could not determine version of {__name__}\n{e!s}", stacklevel=2)
    __version__ = "unknown"

from ._assertion import FreezeAssertion  # noqa: E402
from ._asset_ref import FreezeAssetRef  # noqa: E402
from ._config import register_comparator, register_context  # noqa: E402
from ._context import (  # noqa: E402
    AssetStorage,
    CentralAssetStorage,
    FreezeContext,
    InRepoFreezeContext,
    LocalFreezeContext,
    S3FreezeContext,
    TestLocalAssetStorage,
    stem_test_id,
)
from ._failure_info import FreezeFailureInfo  # noqa: E402
from ._use_freeze_asset import use_freeze_asset  # noqa: E402
from .comparators import Comparator  # noqa: E402

__all__ = [
    "AssetStorage",
    "CentralAssetStorage",
    "Comparator",
    "TestLocalAssetStorage",
    "FreezeAssertion",
    "FreezeAssetRef",
    "FreezeContext",
    "FreezeFailureInfo",
    "InRepoFreezeContext",
    "LocalFreezeContext",
    "S3FreezeContext",
    "use_freeze_asset",
    "stem_test_id",
    "register_comparator",
    "register_context",
]
