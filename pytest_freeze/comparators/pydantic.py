# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from typing import Any

from pydantic import BaseModel
from upath import UPath

from ._base import Comparator


class PydanticComparator(Comparator[BaseModel]):
    """Comparator for pydantic BaseModel objects.

    All kwargs are forwarded to `model_dump` during comparison. Common options:

    - `exclude`: Fields to exclude from comparison (e.g., `exclude={'created_at'}`)
    - `by_alias`: Use field aliases during comparison
    - `exclude_defaults`: Exclude fields with default values from comparison

    Loading an asset via [`load_asset`][pytest_freeze.Comparator.load_asset] requires
    the model class to be passed as ``value_class``, and raises a ``ValueError``
    otherwise.
    """

    def __init__(self, **kwargs: Any) -> None:
        """
        Args:
            **kwargs: Arguments forwarded to `model_dump` when comparing the model and
                the asset.
        """
        self.kwargs = kwargs

    @classmethod
    def _load_asset(
        cls, path: UPath, *, value_class: type[BaseModel] | None = None
    ) -> BaseModel:
        """Load a frozen pydantic model asset from the given path.

        Args:
            path: The path to the asset file.
            value_class: The pydantic model class to load as. This is required for
                PydanticComparator because the model class determines how the JSON
                is deserialized.

        Returns:
            The loaded pydantic model.

        Raises:
            ValueError: If value_class is not provided.
        """
        if value_class is None:
            raise ValueError(
                "PydanticComparator.load_asset requires value_class to be specified. "
                "Pass the model class as value_class."
            )
        stored_json = path.read_text()
        return value_class.model_validate_json(stored_json)

    @classmethod
    def asset_name(cls, asset_key: str | None = None) -> str | None:
        return f"{asset_key}.json" if asset_key is not None else "model.json"

    def freeze_asset(self, value: BaseModel, path: UPath) -> None:
        # Always serialize full model to ensure valid JSON for deserialization
        json_str = value.model_dump_json(indent=2)
        path.write_text(json_str)

    def assert_asset_equal(self, value: BaseModel, path: UPath) -> None:
        __tracebackhide__ = True

        expected = self._load_asset(path, value_class=type(value))
        # Round-trip through JSON so that both sides went through the same
        # serialization, e.g. custom serializers that are lossy in JSON mode
        actual = type(value).model_validate_json(value.model_dump_json())

        # Apply kwargs only during comparison (e.g., exclude fields)
        actual_dump = actual.model_dump(**self.kwargs)
        expected_dump = expected.model_dump(**self.kwargs)

        if actual_dump != expected_dump:
            # Assert on the JSON representation so that the diff matches the asset
            # file. `model_dump_json` does not accept `mode`.
            json_kwargs = {k: v for k, v in self.kwargs.items() if k != "mode"}
            actual_json = actual.model_dump_json(indent=2, **json_kwargs)
            expected_json = expected.model_dump_json(indent=2, **json_kwargs)
            assert actual_json == expected_json
