# CLI Reference

Pytest-freeze command line interface.

**Usage**:

```console
$ pytest-freeze [OPTIONS] COMMAND [ARGS]...
```

**Options**:

* `--version`: Show version and exit.
* `--help`: Show this message and exit.

**Commands**:

* `prune`: Prune unreachable freeze assets from a...
* `update`: Update freeze files by replacing old...
* `compare`: Find the diff of all assets in a PR and...

## `pytest-freeze prune`

Prune unreachable freeze assets from a pointer-based freeze context.

Fetches ``origin`` and scans all of its branches (no tags) for pointer files, then
deletes assets that are not reached by any pointer file from any of these branches.
Local branches that are not pushed to ``origin`` and branches of other remotes are
not scanned, so assets referenced only there are deleted as well.

**Usage**:

```console
$ pytest-freeze prune [OPTIONS]
```

**Options**:

* `--assets-root <str>`: Location of the actual stored assets: a local directory (LocalFreezeContext) or an s3://bucket/path URI (S3FreezeContext).  [required]
* `--in-repo-path <path>`: Path within the repo where assets are stored (use with `CentralAssetStorage`). Mutually exclusive with --scan-root.
* `--scan-root <path>`: Repo-relative root to scan for per-test asset subdirectories (named by --subdir, use with `TestLocalAssetStorage`). Mutually exclusive with --in-repo-path.
* `--subdir <str>`: Name of the per-test asset subdirectory to scan for (only use with --scan-root).  [default: _expectation]
* `--dry-run / --no-dry-run`: Report which assets would be deleted without deleting them (default). Use --no-dry-run to actually delete.  [default: dry-run]
* `--help`: Show this message and exit.

## `pytest-freeze update`

Update freeze files by replacing old freeze files with new ones.

**Usage**:

```console
$ pytest-freeze update [OPTIONS] [path]
```

**Arguments**:

* `path <dir>`: The directory where freeze assets are stored.  [default: (current working directory)]

**Options**:

* `--help`: Show this message and exit.

## `pytest-freeze compare`

Find the diff of all assets in a PR and write them to a JSON file.

**Usage**:

```console
$ pytest-freeze compare [OPTIONS] COMMAND [ARGS]...
```

**Options**:

* `--base-path <dir>`: The path to repository checked out at the base branch of the pull request.  [required]
* `--head-path <dir>`: The path to repository checked out at the head branch of the pull request.  [required]
* `--in-repo-path <path>`: Path within the repo where assets are stored (use with `CentralAssetStorage`). Mutually exclusive with --scan-root.
* `--scan-root <path>`: Repo-relative root to scan for per-test asset subdirectories (named by --subdir, use with `TestLocalAssetStorage`). Mutually exclusive with --in-repo-path.
* `--subdir <str>`: Name of the per-test asset subdirectory to scan for (only used with --scan-root).  [default: _expectation]
* `--output-file <path>`: The JSON file to write the outputs to.  [default: output.json]
* `--data-metric <list[str]>`: Name of a per-column data metric to include in the diff of each parquet file (repeat the option to select several). Valid values are the diffly data metric keys. No metrics are shown by default.
* `--percentage-decimals <int range>`: Number of decimal places in percentage outputs.  [default: 4; x&gt;=0]
* `--help`: Show this message and exit.

**Commands**:

* `in-repo`: Find the diff in in-repo assets.
* `local`: Find the diff in local assets.

### `pytest-freeze compare in-repo`

Find the diff in in-repo assets.

**Usage**:

```console
$ pytest-freeze compare in-repo [OPTIONS]
```

**Options**:

* `--help`: Show this message and exit.

### `pytest-freeze compare local`

Find the diff in local assets.

**Usage**:

```console
$ pytest-freeze compare local [OPTIONS]
```

**Options**:

* `--data-metrics-min-rows <int range>`: Minimum number of rows both sides must have before data metrics are shown (only used with --data-metric) to avoid leaking data.  [default: 100; x&gt;=1]
* `--help`: Show this message and exit.
