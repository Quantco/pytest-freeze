# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from upath import UPath


@dataclass(frozen=True)
class DeferredFreezeFailure:
    asset_path: UPath | None
    message: str | None = None
    asset_key: str | None = None


def _failure_label(failure: DeferredFreezeFailure) -> str:
    if failure.asset_path is not None:
        return str(failure.asset_path)
    if failure.asset_key is not None:
        return f"(new asset: {failure.asset_key})"
    return "(new asset)"


def format_deferred_failures(failures: Sequence[DeferredFreezeFailure]) -> str:
    paths_str = "- " + "\n- ".join(_failure_label(f) for f in failures)
    detailed = "\n".join(
        f"{_failure_label(f)}:\n{f.message}" for f in failures if f.message is not None
    )

    return (
        "Freeze test differences found in "
        f"{len(failures)} file{'s' if len(failures) != 1 else ''}.\n"
        f"{paths_str}\n\n"
        f"{detailed}"
    ).strip()
