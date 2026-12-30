# Plugin Reference

This page lists the command line options, ini options, marker and fixtures that `pytest-freeze` adds to pytest. For
the `pytest-freeze` command, see the [CLI Reference](cli.md).

Throughout this page, a _freeze test_ is a test that requests the `assert_freeze` or `freeze_update` fixture.

## Command Line Options

| Option                       | Description                                                                                                                |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `--freeze-context <context>` | Run tests for the given [context](../guides/contexts.md#running-tests-in-a-context). Defaults to the first registered one. |
| `--freeze-only`              | Only run freeze tests. All other tests are skipped.                                                                        |
| `--freeze-update`            | [Update assets in place](../guides/updating-assets.md#directly-updating-assets) if their comparison fails. Skips all tests that are not freeze tests, disables writing `.new` assets and implies `--freeze-delete-unused`. |
| `--freeze-force`             | Write `.new` assets or update assets for all assertions, even if their comparison passes.                                  |
| `--freeze-write-new`         | Write `.new` candidate assets on mismatch. Restores the default if disabled through `freeze_write_new`.                    |
| `--freeze-no-write-new`      | Do not write `.new` candidate assets on mismatch.                                                                          |
| `--freeze-defer-failures`    | Collect the failures of all `assert_freeze` calls in a test and report them together at the end of the test.              |
| `--freeze-no-defer-failures` | Fail on the first mismatch, even if failures are deferred automatically because `.new` assets are written.                 |
| `--freeze-ignore-unused`     | Ignore [stale assets](../guides/updating-assets.md#stale-assets) instead of failing.                                       |
| `--freeze-delete-unused`     | Delete stale assets instead of failing. For pointer-based contexts, only the pointer files are deleted.                    |

The following combinations are rejected:

- `--freeze-write-new` with `--freeze-no-write-new` or `--freeze-update`,
- `--freeze-force` with `--freeze-no-write-new`,
- `--freeze-defer-failures` with `--freeze-no-defer-failures`,
- `--freeze-ignore-unused` with `--freeze-delete-unused`.

### Deferred Failures

Whether the failures of all `assert_freeze` calls in a test are reported together at the end of the test, or the
test fails on the first mismatch, is resolved in this order:

1. `--freeze-no-defer-failures`: fail on the first mismatch.
2. `--freeze-defer-failures`: defer failures.
3. Otherwise, failures are deferred if `.new` assets are written, which is the default.

Missing assets are an exception: if no `.new` assets are written, a missing asset always fails the test immediately,
unless it is created with `--freeze-update`.
Deferral has no effect with `--freeze-update`, since mismatches don't fail the test in that case.

`--freeze-no-defer-failures` is useful for [interactive debugging](../guides/investigating-failures.md), but not
recommended otherwise if tests have multiple `assert_freeze` calls: only the candidate of the first mismatch is
written.

## Ini Options

Set these in the `[tool.pytest.ini_options]` section of `pyproject.toml` (or any other pytest configuration file).

| Option                 | Default | Description                                                     |
| ---------------------- | ------- | --------------------------------------------------------------- |
| `freeze_write_new`     | `true`  | Write `.new` candidate assets on assertion mismatch.            |
| `freeze_ignore_unused` | `false` | Ignore stale (unused) freeze assets instead of failing.         |
| `freeze_delete_unused` | `false` | Delete stale (unused) freeze assets instead of failing.         |

`--freeze-write-new` and `--freeze-no-write-new` override `freeze_write_new`. The other two options can only be
enabled from the command line, not disabled. If `freeze_ignore_unused` or `--freeze-ignore-unused` is set, stale
assets are kept even if deletion is enabled through `freeze_delete_unused` or `--freeze-update`.

## Marker

`@pytest.mark.freeze` configures a test that reads or writes freeze assets. All arguments are optional:

| Argument  | Description                                                                                                                |
| --------- | -------------------------------------------------------------------------------------------------------------------------- |
| `id`      | A custom [freeze test ID](../guides/writing-tests.md#freeze-test-ids) instead of the one derived from the node ID.         |
| `context` | The name of a context or a list of context names to run the test in. Defaults to the default context.                      |
| `uses`    | A freeze test ID or a list of IDs whose assets the test [reads directly](../guides/dependencies.md#using-assets-directly). |

## Fixtures

| Fixture          | Scope    | Description                                                                                           |
| ---------------- | -------- | ----------------------------------------------------------------------------------------------------- |
| `assert_freeze`  | function | The [`FreezeAssertion`][pytest_freeze.FreezeAssertion] for the current test.                           |
| `freeze_context` | session  | The [`FreezeContext`][pytest_freeze.FreezeContext] that tests run in, selected with `--freeze-context`. |

The plugin also provides the session-scoped fixtures `freeze_write_new`, `freeze_update`, `freeze_force`,
`freeze_defer_failures`, `freeze_ignore_unused` and `freeze_delete_unused`, which expose the resolved settings as
booleans. Requesting `freeze_update` makes a test a freeze test.

## Hooks

The [`pytest_freeze_configure`][pytest_freeze.hookspecs.pytest_freeze_configure] and
[`pytest_freeze_on_failure`][pytest_freeze.hookspecs.pytest_freeze_on_failure] hooks are documented in the
[API reference](api/hooks.md).
