# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from upath import UPath

from pytest_freeze._context._base import AssetPointer
from pytest_freeze._context.asset_storage import validate_subdir
from pytest_freeze.cli.app import cli
from pytest_freeze.cli.compare._dircmp import (
    Dircmp,
    find_diffs_in_test_local_asset_pairs,
)

if TYPE_CHECKING:
    from diffly.metrics.data import DataMetric


@dataclass
class Config:
    diff_files: list[tuple[UPath, UPath]]
    head_root: Path
    output_file: Path
    data_metrics: dict[str, DataMetric]
    percentage_decimals: int = 4


compare = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Find the diff of all assets in a PR and write them to a JSON file.",
)
cli.add_typer(compare, name="compare")


@compare.callback()
def _compare_main(
    ctx: typer.Context,
    base_path: Annotated[
        Path,
        typer.Option(
            exists=True,
            file_okay=False,
            help="The path to repository checked out at the base branch of the pull request.",
        ),
    ],
    head_path: Annotated[
        Path,
        typer.Option(
            exists=True,
            file_okay=False,
            help="The path to repository checked out at the head branch of the pull request.",
        ),
    ],
    in_repo_path: Annotated[
        Path | None,
        typer.Option(
            help=(
                "Path within the repo where assets are stored "
                "(use with `CentralAssetStorage`). Mutually exclusive with --scan-root."
            ),
        ),
    ] = None,
    scan_root: Annotated[
        Path | None,
        typer.Option(
            help=(
                "Repo-relative root to scan for per-test asset subdirectories "
                "(named by --subdir, use with `TestLocalAssetStorage`). Mutually "
                "exclusive with --in-repo-path."
            ),
        ),
    ] = None,
    subdir: Annotated[
        str,
        typer.Option(
            help=(
                "Name of the per-test asset subdirectory to scan for "
                "(only used with --scan-root)."
            ),
        ),
    ] = "_expectation",
    output_file: Annotated[
        Path,
        typer.Option(help="The JSON file to write the outputs to."),
    ] = Path("output.json"),
    data_metric: Annotated[
        list[str] | None,
        typer.Option(
            help=(
                "Name of a per-column data metric to include in the diff of each "
                "parquet file (repeat the option to select several). Valid values are "
                "the diffly data metric keys. No metrics are shown by default."
            ),
        ),
    ] = None,
    percentage_decimals: Annotated[
        int,
        typer.Option(
            min=0,
            help="Number of decimal places in percentage outputs.",
        ),
    ] = 4,
) -> None:
    """Find the diff of all assets in a PR and write them to a JSON file."""
    from diffly.metrics.data import DEFAULT_DATA_METRICS

    if (in_repo_path is None) == (scan_root is None):
        raise typer.BadParameter(
            "Exactly one of --in-repo-path or --scan-root must be set."
        )

    # Resolve requested metric names and reject invalid values.
    selected_metrics: dict[str, DataMetric] = {}
    for name in data_metric or []:
        if name not in DEFAULT_DATA_METRICS:
            raise typer.BadParameter(
                f"Unknown data metric {name!r}. Valid values are: "
                f"{', '.join(DEFAULT_DATA_METRICS)}.",
                param_hint="--data-metric",
            )
        selected_metrics[name] = DEFAULT_DATA_METRICS[name]

    if in_repo_path is not None:
        cmp = Dircmp(base_path / in_repo_path, head_path / in_repo_path)
        diff_files = cmp.diff_files
    else:
        assert scan_root is not None
        try:
            validate_subdir(subdir)
        except ValueError as e:
            raise typer.BadParameter(str(e), param_hint="--subdir") from e
        diff_files = find_diffs_in_test_local_asset_pairs(
            base_path, head_path, scan_root, subdir
        )

    output_file.parent.mkdir(parents=True, exist_ok=True)
    ctx.obj = Config(
        diff_files, head_path, output_file, selected_metrics, percentage_decimals
    )


@compare.command("in-repo")
def in_repo(ctx: typer.Context) -> None:
    """Find the diff in in-repo assets."""
    from pytest_freeze.cli.compare._comparison import Comparison, compare_parquets
    from pytest_freeze.cli.compare._output import Output

    config: Config = ctx.obj

    comparisons: dict[str, Comparison] = {}
    for old, new in config.diff_files:
        if old.suffix != ".parquet":
            continue
        target = str(new.relative_to(str(config.head_root)))
        comparisons[target] = compare_parquets(
            old,
            new,
            sensitive=False,
            data_metrics=config.data_metrics,
            percentage_decimals=config.percentage_decimals,
        )

    output = Output.from_comparisons(comparisons)
    output.write_json(config.output_file)


@compare.command("local")
def local(
    ctx: typer.Context,
    data_metrics_min_rows: Annotated[
        int,
        typer.Option(
            min=1,
            help=(
                "Minimum number of rows both sides must have before data metrics are "
                "shown (only used with --data-metric) to avoid leaking data."
            ),
        ),
    ] = 100,
) -> None:
    """Find the diff in local assets."""
    from pytest_freeze.cli.compare._comparison import Comparison, compare_directories
    from pytest_freeze.cli.compare._output import Output

    config: Config = ctx.obj

    comparisons: dict[str, Comparison] = {}
    for old, new in config.diff_files:
        if old.suffix != ".json":
            continue

        pointer_old = AssetPointer.read(Path(str(old)))
        pointer_new = AssetPointer.read(Path(str(new)))

        target = str(new.relative_to(str(config.head_root)))
        comparisons[target] = compare_directories(
            pointer_old.freeze_path,
            pointer_new.freeze_path,
            data_metrics=config.data_metrics,
            percentage_decimals=config.percentage_decimals,
            data_metrics_min_rows=data_metrics_min_rows,
        )

    output = Output.from_comparisons(comparisons)
    output.write_json(config.output_file)
