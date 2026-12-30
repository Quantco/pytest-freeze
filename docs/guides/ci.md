# Freeze Tests in CI

This page describes how to run freeze tests in CI and how to review asset changes in pull requests.

For in-repo assets in text formats, changes show up directly in the diff of a pull request. Binary assets (e.g. Parquet
files) and assets stored outside the repository are harder to review. `pytest-freeze` provides CLI commands that help
with both reviewing asset changes and keeping the asset storage of pointer-based contexts clean. The
[CLI Reference](../reference/cli.md) lists all options of these commands.

## Running Freeze Tests in CI

In CI, freeze tests should only check the committed assets. Run them with `--freeze-no-write-new`, so that no
candidates are written and missing assets fail immediately:

```bash
pytest --freeze-no-write-new
```

Since stale assets fail the tests by default, this also catches assets that existing tests no longer use, e.g. after
an `asset_key` changed. Assets of deleted or renamed tests are not detected. If you
use several [contexts](contexts.md), run pytest once per context with `--freeze-context`. Contexts whose assets are
not available in CI, e.g. assets on a local disk, can only be checked on the machines that store them.

## Summarizing Asset Changes with `pytest-freeze compare`

The `compare` subcommand summarizes the differences between two checkouts of a repository into a single JSON file. It is
intended for CI workflows that surface freeze asset changes on a pull request (e.g. by posting a sticky review comment
that lists every affected asset).

```bash
pytest-freeze compare --base-path BASE --head-path HEAD (--in-repo-path PATH | --scan-root ROOT) [--subdir SUBDIR] [--output-file FILE] [--data-metric METRIC ...] [--percentage-decimals N] in-repo
pytest-freeze compare --base-path BASE --head-path HEAD (--in-repo-path PATH | --scan-root ROOT) [--subdir SUBDIR] [--output-file FILE] [--data-metric METRIC ...] [--percentage-decimals N] local [--data-metrics-min-rows N]
```

All options except `--data-metrics-min-rows` belong to `compare` and must be passed before the `in-repo` or `local`
subcommand.

Required options:

- `--base-path`: path to a checkout of the pull request's base (e.g. `main`).
- `--head-path`: path to a checkout of the pull request's head (i.e. the branch being merged).
- Exactly one of the following options, depending on the storage type used in the context for which the CLI is run:
    - `--in-repo-path` (for `CentralAssetStorage`): Path that was used for the `CentralAssetStorage` (i.e., relative
      path to freeze assets).
    - `--scan-root` (for `TestLocalAssetStorage`): Path that contains all asset subdirectories for
      `TestLocalAssetStorage` (usually this is the tests directory). In case you use a non-default `subdir`, specify
      this with `--subdir`.

Further options:

- `--output-file`: path to the JSON file to write the result to. Defaults to `output.json`. Parent directories are
  created automatically.
- `--percentage-decimals N`: number of decimal places in percentage outputs (default: `4`, minimum: `0`).
- `--data-metric METRIC`: add a per-column metric to the "Data Inspection" section of each parquet diff, shown side by
  side for base and head. Repeat the option to select several metrics. Valid values are the diffly data metric keys. No
  metrics are shown by default.

The CLI exposes two subcommands corresponding to the two ways `pytest-freeze` stores assets:

- `pytest-freeze compare ... in-repo`: scans `--in-repo-path` or `--scan-root` for `.parquet` files that differ
  between base and head and emits a structured diff for each. Non-binary files do not need to be compared because they
  directly show up in the PR diff. Use this with `InRepoFreezeContext`.
- `pytest-freeze compare ... local`: scans `--in-repo-path` or `--scan-root` for `.json` pointer files (as produced by
  `LocalFreezeContext` or `S3FreezeContext`), follows each pointer to its backing freeze directory, and emits a
  directory-level diff. Parquet files inside those directories are compared semantically, so files with byte
  differences that represent the same data are classified as equal. Accepts `--data-metrics-min-rows N` (default
  `100`): Only include the data inspection section if both data frames have at least `N` rows to avoid leaking data.

The output JSON is a list of objects with the following shape:

```json
[
  {
    "path": "tests/assets/freeze/example.parquet",
    "body": "<markdown describing the diff>",
    "autoresolve": false
  }
]
```

`autoresolve` is `true` when all assets are semantically equal even though at least one asset differs on disk
(otherwise, no comparison would have been triggered).

## Pruning Unreferenced Assets

The `prune` subcommand deletes freeze assets from a **pointer-based** context (`LocalFreezeContext` or
`S3FreezeContext`) that are no longer referenced by any pointer file on any remote branch. This is useful to reclaim
space in the shared asset store (a local directory or S3 bucket) once pointers were overwritten or branches that
overwrote assets have been abandoned.

```bash
pytest-freeze prune --assets-root ROOT (--in-repo-path PATH | --scan-root ROOT) [--subdir SUBDIR] [--dry-run | --no-dry-run]
```

Options:

- `--assets-root` (required): location of the actual stored assets — a local directory (`LocalFreezeContext`) or an
  `s3://bucket/path` URI (`S3FreezeContext`) to be pruned.
- Exactly one of the following, depending on how pointer files are stored in the repository:
    - `--in-repo-path` (for `CentralAssetStorage`): path within the repo where pointer files are stored.
    - `--scan-root` (for `TestLocalAssetStorage`): repo-relative root to scan for per-test `<subdir>/` pointer
      directories. Combine with `--subdir` if you use a non-default subdirectory name (default: `_expectation`).
- `--dry-run` / `--no-dry-run`: by default (`--dry-run`) the command only reports which assets _would_ be deleted. Pass
  `--no-dry-run` to actually delete them.

Only remote branches are scanned for pointer files, tags are not considered. To see those branches, `prune` must run
inside a git checkout and fetch from `origin`.

!!! warning

    As a safeguard against misconfiguration, if _every_ existing asset is found to be unreachable, `prune` refuses to
    delete anything and exits with an error. This usually signals that `--assets-root`, `--in-repo-path`, or
    `--scan-root` points at the wrong location. Delete such assets manually if it is genuinely intended.
