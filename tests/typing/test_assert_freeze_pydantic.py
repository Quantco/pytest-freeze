# Copyright (c) QuantCo 2026
# SPDX-License-Identifier: BSD-3-Clause

from unittest.mock import MagicMock

from pydantic import BaseModel, Field

from pytest_freeze import FreezeAssertion


class _Model(BaseModel):
    value: int
    created_at: str = Field(alias="createdAt")


def test_model_dump_kwargs() -> None:
    """``model_dump`` arguments are accepted for pydantic models."""
    assert_freeze: FreezeAssertion = MagicMock(spec=FreezeAssertion)
    assert_freeze(
        _Model(value=1, createdAt="today"),
        exclude={"created_at"},
        by_alias=True,
        asset_key="model",
    )
