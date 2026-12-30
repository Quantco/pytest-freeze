# Updating Assets

Usually, freeze tests assert that the output of certain code does not change. If changes are intended, the freeze
assets must be updated to the new output. `pytest-freeze` supports that in two ways: You can (1) generate `.new`
versions of the assets for manual inspection or (2) directly update freeze assets in place.

In both cases, `pytest-freeze` only rewrites assets whose comparison fails. This minimizes the number of changes and
reduces merge conflicts.

Which way to choose depends on where you review the changes:

- Use `.new` candidates (the default) if you can inspect the diff in place, i.e. compare each candidate with the
  frozen asset next to it.
- Prefer `--freeze-update` if inspecting the candidates in place is cumbersome and you rely on a CI-based comparison
  (see [`pytest-freeze compare`](ci.md#summarizing-asset-changes-with-pytest-freeze-compare)) to review the changes. It
  also deletes stale assets.

## Writing Candidate Replacement Assets (`.new`)

By default, when a freeze assertion fails, `pytest-freeze` writes a "candidate" replacement asset next to the frozen
one, using a `.new` suffix. This makes it easy to see what the updated asset _would_ look like without actually
modifying the frozen assets. To ensure that replacement assets are written for all changing assets, failures are
automatically deferred as with `--freeze-defer-failures` in this case.

The behavior depends on the context:

- For in-repo contexts, each asset file or directory is written with a `.new` suffix appended to its name, alongside
  the original asset.
- For pointer-based contexts (local, S3), a `.json.new` pointer file is created next to the original pointer file.

This is handy for workflows like:

1. Run tests (`.new` files are written automatically on mismatch).
2. Compare `*.new` files to existing assets.
3. Accept changes using one of the following options:
    - Run `pytest-freeze update` to automatically replace all original assets with their `.new` versions.
    - Manually rename/move `asset.new` over `asset` to accept individual changes.

If a `.new` asset already exists, it is overwritten. When a test passes while candidates are written, leftover
candidates for asset keys that the test no longer uses and that have no stored asset are deleted automatically.
Candidates are only meant for review, so add `*.new` to your `.gitignore`.

Writing candidates can be controlled globally via the `freeze_write_new` ini option:

```toml
# pyproject.toml
[tool.pytest.ini_options]
freeze_write_new = false
```

For individual test runs, use the following command line options:

- `--freeze-no-write-new`: disable writing `.new` assets on assertion mismatch.
- `--freeze-write-new`: re-enable writing `.new` assets, if it was deactivated through the ini option.

In CI, nobody reviews the candidates, so pass `--freeze-no-write-new` there (see
[Running Freeze Tests in CI](ci.md#running-freeze-tests-in-ci)).

### Accepting Candidates with `pytest-freeze update`

`pytest-freeze` provides a CLI command to accept all `.new` assets at once:

```bash
pytest-freeze update [PATH]
```

This command scans the specified directory (defaults to the current working directory) for all `.new` files and
directories, and replaces the original assets with them:

```bash
# Accept all .new assets in the current directory (recursively)
pytest-freeze update

# Accept all .new assets in a specific directory
pytest-freeze update tests/assets
```

The command renames _every_ file or directory ending in `.new` below the given directory, so pass the directory that
contains your assets if other `.new` files exist in your project.

## Directly Updating Assets

If you want to directly update all assets that need to be updated, run `pytest` with the `--freeze-update` option. In
this case, `assert_freeze` checks if the test would fail with the existing asset (using the relevant comparator), and
updates the asset with the new result only if necessary. Writing `.new` assets is disabled automatically in this mode,
since the original assets are replaced directly.

`--freeze-update` also deletes stale assets (see [below](#stale-assets)) and skips all tests that are not
[freeze tests](concepts.md#freeze-tests-and-assets), i.e. that don't request the `assert_freeze` or `freeze_update`
fixture. This includes tests that only [read the assets of other tests](dependencies.md).

## Force Mode

If you want to write candidate replacement assets or update assets for all tests and assertions (independent of whether
updates are necessary), run the tests with the `--freeze-force` option.

## Stale Assets

By default, `pytest-freeze` fails tests that have stale (unused) freeze assets. This happens when a test previously
created assets that are no longer used (e.g., after removing an `assert_freeze` call or changing an `asset_key`).
Stale assets are only checked for tests that pass.

Control this behavior with:

- `--freeze-ignore-unused`: Ignore stale assets instead of failing.
- `--freeze-delete-unused`: Delete stale assets instead of failing. For pointer-based contexts (`LocalFreezeContext`,
  `S3FreezeContext`), this only removes the pointer JSON files; the actual freeze assets remain in their storage
  location.

These can also be set via ini options (`freeze_ignore_unused`, `freeze_delete_unused`). The command line options can
only enable these settings, not disable them if they are enabled in the ini file. Ignoring takes precedence: if
`freeze_ignore_unused` is enabled, stale assets are kept even with `--freeze-delete-unused` or `--freeze-update`.

!!! warning

    Stale assets are only detected for tests that still exist. If you rename or delete a freeze test, or change its
    ID, its assets are left behind without any failure: its asset directory for in-repo contexts, and its pointer files
    for pointer-based contexts. Delete them manually. For pointer-based contexts, only delete the pointer files, since
    other branches may still reference the assets they point to.

To delete assets from a pointer-based context's storage that are no longer referenced by any branch, use
[`pytest-freeze prune`](ci.md#pruning-unreferenced-assets).
