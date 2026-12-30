# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from collections.abc import Callable, Generator, Iterable, Iterator, Set
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import pytest
from pytest import StashKey, TestReport

from . import hookspecs
from ._assertion import FreezeAssertion
from ._config import (
    PLUGIN_NAME,
    FreezePlugin,
    clear_contexts,
    get_plugin,
    parse_context_name,
    register_default_comparators,
)
from ._context import FreezeContext
from ._context.test_file_mapping import (
    clear_test_file_paths,
    set_test_file_paths,
)
from ._deferred_failures import (
    DeferredFreezeFailure,
    format_deferred_failures,
)
from ._summary import (
    FreezeAssetEvent,
    FreezeRunSummary,
    get_summary,
    init_summary,
    render_summary,
)
from ._use_freeze_asset import FREEZE_USES_ATTR
from ._utils import path_to_string

# The attribute name used to store deferred failures on test items
_DEFERRED_FAILURES_ATTR = "__pytest_freeze_deferred_failures"

# Stash key for storing test phase reports (setup, call, teardown)
# Used to detect if test failed before running stale asset check in fixture teardown
_phase_report_key = StashKey[dict[str, TestReport]]()


def _deferred_failure_callback(
    item: pytest.Item,
) -> Callable[[DeferredFreezeFailure], None]:
    """Create a callback that records deferred freeze failures on a pytest item.

    The returned callback stores failures on the item so that `pytest_runtest_call` can fail the test
    once at the end of the call phase.
    """

    def _callback(failure: DeferredFreezeFailure) -> None:
        existing: list[DeferredFreezeFailure] | None = getattr(
            item, _DEFERRED_FAILURES_ATTR, None
        )
        if existing is None:
            setattr(item, _DEFERRED_FAILURES_ATTR, [failure])
        else:
            existing.append(failure)

    return _callback


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addini(
        "freeze_write_new",
        help=(
            "whether to write replacement assets with `.new` suffix on assertion "
            "mismatch (default: true)"
        ),
        type="bool",
        default=True,
    )
    parser.addini(
        "freeze_ignore_unused",
        help=(
            "whether to ignore stale (unused) freeze assets instead of failing "
            "(default: false)"
        ),
        type="bool",
        default=False,
    )
    parser.addini(
        "freeze_delete_unused",
        help=(
            "whether to delete stale (unused) freeze assets instead of failing "
            "(default: false)"
        ),
        type="bool",
        default=False,
    )

    group = parser.getgroup("freeze")
    group.addoption(
        "--freeze-no-write-new",
        action="store_true",
        default=False,
        help=(
            "disable writing replacement assets with `.new` suffix on assertion "
            "mismatch (overrides the default behavior and ini option)"
        ),
    )
    group.addoption(
        "--freeze-write-new",
        action="store_true",
        default=False,
        help=(
            "enable writing replacement assets with `.new` suffix on assertion "
            "mismatch (restores the default if overridden by ini option)"
        ),
    )
    group.addoption(
        "--freeze-update",
        action="store_true",
        default=False,
        help="update the freeze test assets if necessary",
    )
    group.addoption(
        "--freeze-force",
        action="store_true",
        default=False,
        help="force-update the freeze test assets or write `.new` files, even if the update is not necessary",
    )
    group.addoption(
        "--freeze-context",
        action="store",
        default=None,
        help="the context to use for tests reading or writing freeze assets",
    )
    group.addoption(
        "--freeze-only",
        action="store_true",
        default=False,
        help="only run tests that write freeze assets",
    )
    group.addoption(
        "--freeze-defer-failures",
        action="store_true",
        default=False,
        help=(
            "defer failures from multiple `assert_freeze` calls until the end of the test, "
            "collecting all differences and failing once"
        ),
    )
    group.addoption(
        "--freeze-no-defer-failures",
        action="store_true",
        default=False,
        help=(
            "disable deferred failures, even when write_new is active "
            "(overrides the automatic defer_failures behavior)"
        ),
    )
    group.addoption(
        "--freeze-ignore-unused",
        action="store_true",
        default=False,
        help="ignore stale (unused) freeze assets instead of failing",
    )
    group.addoption(
        "--freeze-delete-unused",
        action="store_true",
        default=False,
        help="delete stale (unused) freeze assets instead of failing",
    )


def pytest_addhooks(pluginmanager: pytest.PytestPluginManager) -> None:
    pluginmanager.add_hookspecs(hookspecs)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "freeze: configure a test reading or writing freeze assets"
    )

    clear_contexts()
    clear_test_file_paths()
    register_default_comparators()
    init_summary(config)
    config.pluginmanager.hook.pytest_freeze_configure()

    # Get ini values
    ini_write_new = bool(config.getini("freeze_write_new"))
    ini_ignore_unused = bool(config.getini("freeze_ignore_unused"))
    ini_delete_unused = bool(config.getini("freeze_delete_unused"))

    # Get option values
    option_no_write_new = bool(config.getoption("freeze_no_write_new"))
    option_write_new = bool(config.getoption("freeze_write_new"))
    option_update = bool(config.getoption("freeze_update"))
    option_force = bool(config.getoption("freeze_force"))
    option_ignore_unused = bool(config.getoption("freeze_ignore_unused"))
    option_delete_unused = bool(config.getoption("freeze_delete_unused"))

    # Validate mutually exclusive options
    if option_write_new and option_no_write_new:
        raise pytest.UsageError(
            "Unsupported option combination: --freeze-write-new and "
            "--freeze-no-write-new are mutually exclusive."
        )
    if option_force and option_no_write_new:
        raise pytest.UsageError(
            "Unsupported option combination: --freeze-force and "
            "--freeze-no-write-new are mutually exclusive."
        )
    if option_update and option_write_new:
        raise pytest.UsageError(
            "Unsupported option combination: --freeze-write-new can't be "
            "combined with --freeze-update."
        )
    if option_ignore_unused and option_delete_unused:
        raise pytest.UsageError(
            "Unsupported option combination: --freeze-ignore-unused and "
            "--freeze-delete-unused are mutually exclusive."
        )

    # Get defer_failures options
    option_defer_failures = bool(config.getoption("freeze_defer_failures"))
    option_no_defer_failures = bool(config.getoption("freeze_no_defer_failures"))

    if option_defer_failures and option_no_defer_failures:
        raise pytest.UsageError(
            "Unsupported option combination: --freeze-defer-failures and "
            "--freeze-no-defer-failures are mutually exclusive."
        )

    # Determine write_new (by priority):
    write_new = (
        # 1. --freeze-update disables write_new (updating replaces assets, .new files redundant)
        False
        if option_update
        # 2. Is --freeze-write-new set?
        else True
        if option_write_new
        # 3. Is --freeze-no-write-new set?
        else False
        if option_no_write_new
        # 4. ini option (default true)
        else ini_write_new
    )

    # Determine defer_failures (by priority):
    # 1. --freeze-no-defer-failures explicitly disables (overrides write_new default)
    # 2. --freeze-defer-failures explicitly enables
    # 3. write_new implies defer_failures (to ensure all .new files are written)
    defer_failures = (
        False
        if option_no_defer_failures
        else True
        if option_defer_failures
        else write_new
    )

    # Determine ignore_unused: CLI option takes precedence over ini
    ignore_unused = option_ignore_unused or ini_ignore_unused

    # Determine delete_unused: --freeze-update implies --freeze-delete-unused
    delete_unused = option_update or option_delete_unused or ini_delete_unused

    plugin = FreezePlugin(
        write_new=write_new,
        update=option_update,
        force=option_force,
        defer_failures=defer_failures,
        ignore_unused=ignore_unused,
        delete_unused=delete_unused,
    )
    config.pluginmanager.register(plugin, PLUGIN_NAME)
    for _, context in plugin.contexts:
        context.storage.configure(config)


def pytest_collection_modifyitems(
    session: pytest.Session, config: pytest.Config, items: list[pytest.Item]
) -> None:
    plugin = get_plugin(config)
    plugin_contexts = plugin.all_contexts()
    context_name = parse_context_name(config)
    default_context_name = plugin.default_context().name
    active_context_name = plugin.active_context(context_name).name

    # Iterate over all tests. Here, we do a bunch of stuff:
    #  - Build a mapping from nodeid to item for all tests
    #  - Build a mapping from freeze test ID to nodeid for active-context freeze tests
    #  - Build a mapping from freeze test ID to test file path for active-context freeze tests
    #  - Build a mapping from nodeid to input freeze test ID for all tests
    #  - Add markers to skip tests under certain conditions
    freeze_only: bool = config.getoption("freeze_only")
    all_node_ids: dict[str, pytest.Item] = {}
    all_test_ids: dict[str, str] = {}
    all_test_file_paths: dict[str, Path] = {}
    all_freeze_dependencies: dict[str, list[str]] = {}
    for item in items:
        # 1) Check item contexts
        item_contexts = _get_item_contexts(item, default_context=default_context_name)
        if unknown := item_contexts - plugin_contexts:
            raise ValueError(
                f"Unknown context(s) '{', '.join(unknown)}' found for test '{item.nodeid}'."
            )

        is_item_freeze_test = any(
            marker in getattr(item, "fixturenames")
            for marker in ["assert_freeze", "freeze_update"]
        )

        # 2) Populate mappings (only freeze tests in the active context produce assets)
        all_node_ids[item.nodeid] = item
        all_freeze_dependencies[item.nodeid] = sorted(
            {*_get_item_dependencies(item), *_get_fixture_dependencies(item)}
        )
        if is_item_freeze_test:
            _check_parametrize_has_explicit_ids(item)
            test_id = test_id_from_item(item)
            if active_context_name in item_contexts:
                if test_id in all_test_ids:
                    raise ValueError(
                        f"Duplicate freeze test ID '{test_id}' in context "
                        f"'{active_context_name}': '{all_test_ids[test_id]}' and "
                        f"'{item.nodeid}'."
                    )
                all_test_ids[test_id] = item.nodeid
                all_test_file_paths[test_id] = Path(item.path)

        # 3) Skip tests which are not marked for the active context
        if active_context_name not in item_contexts:
            item.add_marker(
                pytest.mark.skip(reason=f"skipped for freeze context '{context_name}'")
            )

        # 4) Skip non-freeze tests if `--freeze-update` or `--freeze-only` is set
        if plugin.update and not is_item_freeze_test:
            item.add_marker(
                pytest.mark.skip(
                    reason=(
                        "skipped as `--freeze-update` only affects freeze tests that "
                        "write assets"
                    )
                )
            )
        elif freeze_only and not is_item_freeze_test:
            item.add_marker(
                pytest.mark.skip(
                    reason=(
                        "skipped as `--freeze-only` only runs freeze tests that write "
                        "assets"
                    )
                )
            )

    # Sort tests to ensure that freeze test dependencies are available
    graph: dict[str, list[str]] = {
        node_id: [all_test_ids[dep] for dep in dependencies if dep in all_test_ids]
        for node_id, dependencies in all_freeze_dependencies.items()
    }
    try:
        sorter = TopologicalSorter(graph)
        node_id_order = sorter.static_order()
        items[:] = [all_node_ids[node_id] for node_id in node_id_order]
    except CycleError as e:
        raise ValueError(
            f"Cycle detected in freeze test dependencies: {e.args[1]}"
        ) from e

    # Make test file paths globally accessible for TestLocalAssetStorage
    set_test_file_paths(all_test_file_paths)


def _get_item_contexts(item: pytest.Item, *, default_context: str) -> set[str]:
    marker = item.get_closest_marker("freeze")
    if marker is None or "context" not in marker.kwargs:
        return {default_context}

    choice = marker.kwargs["context"]
    if isinstance(choice, str):
        return {choice}
    if isinstance(choice, Iterable):
        return set(choice)
    raise ValueError(f"Invalid `context` value in `freeze` marker: {choice!r}")


def _get_item_dependencies(item: pytest.Item) -> list[str]:
    """Collect freeze test IDs that the item depends on directly (i.e., declared via
    `freeze(uses=...)` marker kwarg)."""
    marker = item.get_closest_marker("freeze")
    if marker is None or "uses" not in marker.kwargs:
        return []

    uses = marker.kwargs["uses"]
    if isinstance(uses, str):
        return [uses]
    if isinstance(uses, Iterable):
        dependencies: list[str] = []
        for test_id in uses:
            if not isinstance(test_id, str):
                raise ValueError(
                    f"Invalid item in `uses`: expected str, "
                    f"got {type(test_id).__name__}"
                )
            dependencies.append(test_id)
        return dependencies
    raise ValueError(f"Invalid `uses` value in `freeze` marker: {uses!r}")


def _get_fixture_dependencies(item: pytest.Item) -> list[str]:
    """Collect freeze test IDs that the item depends on through fixtures that use freeze
    assets.

    Walks all fixtures pytest resolved for the item (direct and transitive) and
    reads freeze test IDs that were annotated using the `use_freeze_asset`
    decorator.
    """
    dependencies: list[str] = []
    for fixturedefs in item._fixtureinfo.name2fixturedefs.values():  # type: ignore[attr-defined]
        # Multiple defs exist when a fixture is overridden; the last entry is the
        # active one that pytest will use.
        active = fixturedefs[-1]
        uses = getattr(active.func, FREEZE_USES_ATTR, ())
        dependencies.extend(uses)
    return dependencies


def _check_parametrize_has_explicit_ids(item: pytest.Item) -> None:
    """Check that all parametrize markers on the item have explicit IDs.

    Raises ValueError if any parametrize marker has values without explicit IDs. This
    ensures freeze test IDs are predictable and readable.
    """
    for marker in item.iter_markers("parametrize"):
        argvalues = marker.args[1]
        for i, value in enumerate(argvalues):
            param_id = getattr(value, "id", None)
            if param_id is None:
                raise ValueError(
                    f"Freeze test '{item.nodeid}' has parametrize without explicit IDs. "
                    f"Use pytest.param(..., id='...') to provide explicit IDs for all "
                    f"parameter values. Parameter at index {i} is missing an ID."
                )
            if "--" in param_id:
                raise ValueError(
                    f"Freeze test '{item.nodeid}' has parametrize with invalid ID "
                    f"'{param_id}'. Parameter IDs must not contain '--' as it is used "
                    f"as a separator in freeze test IDs."
                )


# ------------------------------------------------------------------------------------ #
#                                   HOOK IMPLEMENTATIONS                               #
# ------------------------------------------------------------------------------------ #


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter,
    exitstatus: int,  # noqa: ARG001
    config: pytest.Config,
) -> None:
    """Print a "freeze summary" section reporting freeze events from this run.

    Covers ``.new`` candidate files written, assets created/updated, stale
    (unused) assets deleted or found, and freeze mismatches. The section is
    omitted entirely when there is nothing to report.
    """
    render_summary(terminalreporter, get_summary(config))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None, None, None]:
    """Turn deferred freeze mismatches into a single test failure.

    When ``--freeze-defer-failures`` is enabled, individual mismatches are collected
    during the test (via ``FreezeAssertion(on_assertion_error=...)``). This hook runs
    *after* the test function completed and fails exactly once with the aggregated
    message.

    If the test already failed for another reason, the original failure is preserved
    since it is re-raised by ``yield``.
    """

    result = yield

    if (failures := getattr(item, _DEFERRED_FAILURES_ATTR, None)) is not None:
        delattr(item, _DEFERRED_FAILURES_ATTR)
        pytest.fail(format_deferred_failures(failures), pytrace=False)
    return result


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport(
    item: pytest.Item,
    call: pytest.CallInfo,  # noqa: ARG001
) -> Generator[None, TestReport, TestReport]:
    """Store test phase reports on the item for access during fixture teardown.

    This allows fixtures to check if the test failed before performing cleanup actions
    like stale asset detection. It follows the logic explained in
    https://docs.pytest.org/en/latest/example/simple.html#making-test-result-information-available-in-fixtures
    """
    rep = yield
    item.stash.setdefault(_phase_report_key, {})[rep.when] = rep
    return rep


# ------------------------------------------------------------------------------------ #
#                                       FIXTURES                                       #
# ------------------------------------------------------------------------------------ #


@pytest.fixture(scope="session")
def freeze_context(pytestconfig: pytest.Config) -> FreezeContext:
    plugin = get_plugin(pytestconfig)
    context_name = parse_context_name(pytestconfig)
    return plugin.active_context(context_name)


@pytest.fixture(scope="session")
def freeze_write_new(pytestconfig: pytest.Config) -> bool:
    plugin = get_plugin(pytestconfig)
    return plugin.write_new


@pytest.fixture(scope="session")
def freeze_update(pytestconfig: pytest.Config) -> bool:
    plugin = get_plugin(pytestconfig)
    return plugin.update


@pytest.fixture(scope="session")
def freeze_force(pytestconfig: pytest.Config) -> bool:
    plugin = get_plugin(pytestconfig)
    return plugin.force


@pytest.fixture(scope="session")
def freeze_defer_failures(pytestconfig: pytest.Config) -> bool:
    plugin = get_plugin(pytestconfig)
    return plugin.defer_failures


@pytest.fixture(scope="session")
def freeze_ignore_unused(pytestconfig: pytest.Config) -> bool:
    plugin = get_plugin(pytestconfig)
    return plugin.ignore_unused


@pytest.fixture(scope="session")
def freeze_delete_unused(pytestconfig: pytest.Config) -> bool:
    plugin = get_plugin(pytestconfig)
    return plugin.delete_unused


@pytest.fixture()
def assert_freeze(
    request: pytest.FixtureRequest,
    freeze_context: FreezeContext,
    freeze_write_new: bool,
    freeze_update: bool,
    freeze_force: bool,
    freeze_defer_failures: bool,
    freeze_ignore_unused: bool,
    freeze_delete_unused: bool,
    pytestconfig: pytest.Config,
) -> Iterator[FreezeAssertion]:
    test_id = test_id_from_item(request.node)

    assertion = FreezeAssertion(
        test_id=test_id,
        freeze_context=freeze_context,
        write_new=freeze_write_new,
        update=freeze_update,
        force=freeze_force,
        on_assertion_error=(
            # If failures are deferred, we collect them on the test item instead of failing immediately
            _deferred_failure_callback(request.node) if freeze_defer_failures else None
        ),
        config=pytestconfig,
    )
    yield assertion

    # Check if the test failed - if so, skip stale asset detection because we don't
    # know which assertions would have been reached.
    report = request.node.stash.get(_phase_report_key, {})
    test_failed = ("call" not in report) or report["call"].failed

    summary = get_summary(pytestconfig)

    # Check for stale (unused) assets (only if test passed)
    if not test_failed and not freeze_ignore_unused:
        _check_stale_assets(
            freeze_context,
            test_id,
            used_asset_keys=assertion.used_asset_keys,
            delete_unused=freeze_delete_unused,
            summary=summary,
        )

    # When write_new is enabled, auto-delete stale .new-only assets so they don't
    # accumulate and cause failures after freeze-update runs.
    if not test_failed and freeze_write_new:
        _cleanup_stale_new_only_assets(
            freeze_context,
            test_id,
            used_asset_keys=assertion.used_asset_keys,
        )

    # If we are not updating or writing new assets, we are done after running the test
    if not (freeze_write_new or freeze_update):
        return

    # Otherwise, process each asset_key that was written
    if not assertion.updated_target_paths:
        # No assertions were called, so no updates were made.
        return

    for asset_key, target_path in assertion.updated_target_paths.items():
        metadata = assertion.pointer_metadata.get(asset_key)
        # Choose the appropriate method based on write mode
        if freeze_write_new:
            # Write .new candidate assets next to the existing assets
            # In write_new mode, we don't need to copy unmodified paths since
            # we're writing .new files next to the originals, not replacing them.
            freeze_context.write_new_freeze_path(
                test_id, target_path, asset_key, metadata=metadata
            )
            summary.new_files.append(FreezeAssetEvent(test_id, asset_key))
        else:
            # Normal update mode: need to copy unmodified assets first
            if unmodified_relative_paths := assertion.unmodified_relative_paths.get(
                asset_key, None
            ):
                source_freeze_path = freeze_context.freeze_path(test_id, asset_key)
                assert source_freeze_path is not None
                for path in unmodified_relative_paths:
                    src = source_freeze_path / path
                    dst = target_path / path
                    target_path.fs.copy(
                        path_to_string(src), path_to_string(dst), recursive=True
                    )

            # Update the freeze path to the new path
            freeze_context.update_freeze_path(
                test_id, target_path, asset_key, metadata=metadata
            )
            summary.updated_assets.append(FreezeAssetEvent(test_id, asset_key))


# --------------------------------------- UTILS -------------------------------------- #


def _check_stale_assets(
    freeze_context: FreezeContext,
    test_id: str,
    used_asset_keys: Set[str | None],
    delete_unused: bool,
    summary: FreezeRunSummary,
) -> None:
    """Check for stale (unused) assets and either delete them or fail the test.

    Args:
        freeze_context: The freeze context to check assets in.
        test_id: The test ID to check assets for.
        used_asset_keys: The set of asset keys that were used by the test.
        delete_unused: If True, delete stale assets; if False, fail the test.
        summary: The run summary to record stale asset events on.
    """
    all_assets = set(freeze_context.list_asset_keys(test_id))
    stale_assets = all_assets - used_asset_keys
    if not stale_assets:
        return

    stale_assets_sorted = sorted(
        stale_assets, key=lambda k: "" if k is None else str(k)
    )

    if delete_unused:
        for asset_key in stale_assets_sorted:
            freeze_context.delete_asset(test_id, asset_key)
            summary.stale_deleted.append(FreezeAssetEvent(test_id, asset_key))
    else:
        for asset_key in stale_assets_sorted:
            summary.stale_failed.append(FreezeAssetEvent(test_id, asset_key))
        stale_names = [
            freeze_context.asset_name(test_id, asset_key)
            for asset_key in stale_assets_sorted
        ]
        pytest.fail(
            f"Stale freeze assets found: {stale_names}. "
            "Use --freeze-delete-unused to delete them, "
            "or --freeze-ignore-unused to ignore.",
            pytrace=False,
        )


def _cleanup_stale_new_only_assets(
    freeze_context: FreezeContext,
    test_id: str,
    used_asset_keys: Set[str | None],
) -> None:
    """Delete unused .new-only assets so they don't accumulate across runs."""
    new_only_keys = set(freeze_context.list_new_only_asset_keys(test_id))
    for asset_key in new_only_keys - used_asset_keys:
        freeze_context.delete_asset(test_id, asset_key)


def _sanitize_id_component(value: str) -> str:
    """Sanitize a string for use in freeze test IDs.

    Replaces characters that are disallowed on Windows or prevent polars from reading
    files. See:
    https://github.com/pola-rs/polars/issues/19801
    """
    return value.replace("[", "{").replace("]", "}").replace("/", ".")


def test_id_from_item(item: pytest.Item) -> str:
    """Extract test ID from a pytest item.

    Args:
        item: The pytest item to extract the test ID from.

    Returns:
        The test ID string.
    """
    marker = item.get_closest_marker("freeze")

    # NOTE: For the ID, we have to make sure that we don't use characters that are
    #  (1) disallowed on Windows or (2) prevent polars from reading files.
    #  See also: https://github.com/pola-rs/polars/issues/19801
    path, test_name = item.nodeid.split("::", 1)

    # Extract parametrization suffix if present (e.g., "[param1-param2]" -> "{param1-param2}")
    param_suffix = ""
    if "[" in test_name:
        param_start = test_name.index("[")
        param_suffix = _sanitize_id_component(test_name[param_start:])

    # Check for explicit "id" kwarg
    if marker is not None and "id" in marker.kwargs:
        custom_id = marker.kwargs["id"]
        if "--" in custom_id:
            raise ValueError(
                f"Custom freeze id '{custom_id}' cannot contain '--' (reserved separator)"
            )
        # Append parametrization suffix to custom ID for parametrized tests
        return custom_id + param_suffix

    return _sanitize_id_component(str(path)) + "--" + _sanitize_id_component(test_name)
