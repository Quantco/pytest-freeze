# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import pytest
from upath import UPath

from pytest_freeze._utils import join_asset_name


def test_join_asset_name(tmp_upath: UPath) -> None:
    assert join_asset_name(tmp_upath, "asset.txt") == tmp_upath / "asset.txt"


def test_join_asset_name_none_returns_freeze_path(tmp_upath: UPath) -> None:
    # A ``None`` asset name means the asset *is* the freeze path itself.
    assert join_asset_name(tmp_upath, None) == tmp_upath


@pytest.mark.parametrize(
    "asset_name",
    ["sub/asset.txt", "sub\\asset.txt", "../asset.txt", "..", ".", "a/../b", ""],
)
def test_join_asset_name_rejects_path_logic(tmp_upath: UPath, asset_name: str) -> None:
    with pytest.raises(ValueError, match="single path component"):
        join_asset_name(tmp_upath, asset_name)
