# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from unittest.mock import MagicMock

from upath import UPath

from pytest_freeze import FreezeAssetRef, FreezeContext


def test_asset_ref_path() -> None:
    expected = UPath("/tmp/test1")
    ctx = MagicMock(spec=FreezeContext)
    ctx.expected_freeze_path.return_value = expected

    ref = FreezeAssetRef(freeze_context=ctx, test_id="test1", asset_key="key")

    assert ref.path() == expected
    ctx.expected_freeze_path.assert_called_once_with("test1", "key")
