# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

import json
from pathlib import Path

from pytest_freeze.cli.compare._output import Output


def test_output_write_json_serializes_items(tmp_path: Path) -> None:
    # Arrange
    output = Output(
        items=[
            {"path": "a.parquet", "body": "diff a", "autoresolve": False},
            {"path": "b.parquet", "body": "diff b", "autoresolve": True},
        ]
    )
    target = tmp_path / "out.json"

    # Act
    output.write_json(target)

    # Assert
    assert json.loads(target.read_text()) == output.items
