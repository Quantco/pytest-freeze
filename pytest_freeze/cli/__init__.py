# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

try:
    import tqdm  # noqa: F401
    import typer  # noqa: F401
except ImportError as e:  # pragma: no cover
    raise ImportError(
        "The pytest-freeze CLI requires additional dependencies. Install them with "
        "`pip install pytest-freeze[cli]`."
    ) from e

from pytest_freeze.cli.app import cli
from pytest_freeze.cli.compare import compare
from pytest_freeze.cli.prune import prune
from pytest_freeze.cli.update import update

__all__ = ["cli", "update", "compare", "prune"]
