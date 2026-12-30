# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from upath import UPath

from ._base import Comparator


class IntegerComparator(Comparator[int]):
    """Comparator for integer values."""

    @classmethod
    def _load_asset(cls, path: UPath, *, value_class: type[int] | None = None) -> int:
        return int(path.read_text())

    @classmethod
    def asset_name(cls, asset_key: str | None = None) -> str | None:
        return f"{asset_key}.txt" if asset_key is not None else "value.txt"

    def freeze_asset(self, value: int, path: UPath) -> None:
        path.write_text(str(value))

    def assert_asset_equal(self, value: int, path: UPath) -> None:
        __tracebackhide__ = True
        assert value == self._load_asset(path)
