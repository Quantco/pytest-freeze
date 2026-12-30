# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, TypeAlias, Union

from upath import UPath

from ._base import Comparator

try:
    from pydantic import BaseModel

    _PYDANTIC_AVAILABLE = True
except ImportError:  # pragma: no cover
    _PYDANTIC_AVAILABLE = False

if TYPE_CHECKING:
    JsonSerializable: TypeAlias = (
        int | str | float | bool | None | BaseModel | "NestedValue"
    )
else:
    JsonSerializable: TypeAlias = Union[int, str, float, bool, None, "NestedValue"]
NestedValue = Mapping[str, JsonSerializable] | Sequence[JsonSerializable]

JsonValue: TypeAlias = (
    "int | str | float | bool | None | dict[str, JsonValue] | list[JsonValue]"
)


class NestedTypeComparator(Comparator[NestedValue]):
    """Comparator for sequences and mappings. Freezes and compares values using their
    JSON representation. For convenience, it also supports Pydantic BaseModel instances,
    which are converted to dicts before freezing and comparison.

    Note:
        We use ``Mapping`` and ``Sequence`` (covariant in value types) instead of
        ``dict`` and ``list`` (invariant) to improve type compatibility.
        ``NestedTypeComparator.load_asset`` always returns the JSON representation of
        the frozen asset -- it does not convert pydantic models back to their original types.
    """

    @classmethod
    def _convert_to_json_serializable(cls, value: JsonSerializable) -> JsonValue:
        """Recursively convert BaseModel instances to dicts for JSON serialization."""
        if _PYDANTIC_AVAILABLE and isinstance(value, BaseModel):
            return cls._convert_to_json_serializable(value.model_dump(mode="json"))
        if isinstance(value, Mapping):
            return {k: cls._convert_to_json_serializable(v) for k, v in value.items()}
        if isinstance(value, Sequence) and not isinstance(value, str):
            return [cls._convert_to_json_serializable(v) for v in value]
        return value  # type: ignore[return-value]

    @classmethod
    def _load_asset(
        cls, path: UPath, *, value_class: type[NestedValue] | None = None
    ) -> NestedValue:
        with path.open() as f:
            return json.load(f)

    @classmethod
    def asset_name(cls, asset_key: str | None = None) -> str | None:
        return f"{asset_key}.json" if asset_key is not None else "nested.json"

    def freeze_asset(self, value: NestedValue, path: UPath) -> None:
        serializable = self._convert_to_json_serializable(value)
        with path.open("w") as f:
            json.dump(serializable, f, indent=2)

    def assert_asset_equal(self, value: NestedValue, path: UPath) -> None:
        __tracebackhide__ = True
        expected = self._load_asset(path)
        actual = self._convert_to_json_serializable(value)
        assert actual == expected
