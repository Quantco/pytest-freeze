# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from pytest_freeze.cli.compare._comparison import Comparison


class OutputItem(TypedDict):
    """Structured representation of a single comparison entry written to JSON."""

    path: str
    body: str
    autoresolve: bool


@dataclass
class Output:
    """Collection of `OutputItem` entries serializable to JSON."""

    items: list[OutputItem]

    @classmethod
    def from_comparisons(cls, comparisons: dict[str, Comparison]) -> Output:
        """Create an `Output` from a dict of `Comparison` objects."""
        return cls(
            items=[
                {
                    "path": path,
                    "body": comparison.diff,
                    "autoresolve": comparison.equal,
                }
                for path, comparison in sorted(comparisons.items())
            ]
        )

    def write_json(self, path: Path) -> None:
        """Write all items as a JSON array to ``path``."""
        with path.open("w") as f:
            json.dump(self.items, f, indent=2)
