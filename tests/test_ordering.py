# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from pytest import Pytester

from pytest_freeze._testing import in_repo_context_conftest


def test_topological_sort(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(uses=["test_one", "test_two"])
    def test_three(assert_freeze: FreezeAssertion) -> None:
        assert True

    @pytest.mark.freeze(id="test_two", uses=["test_one"])
    def test_two(assert_freeze: FreezeAssertion) -> None:
        assert True

    @pytest.mark.freeze(id="test_one")
    def test_one(assert_freeze: FreezeAssertion) -> None:
        assert True

    def test_other() -> None:
        assert True
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "-v")

    # Assert
    stdout = result.stdout.str()
    ordered_lines = [line for line in stdout.splitlines() if "PASSED" in line]
    assert "test_one" in ordered_lines[0]
    assert "test_two" in ordered_lines[1]
    assert "test_three" in ordered_lines[2]

    # The other test has to appear here but it doesn't matter when it is executed
    assert "test_other" in stdout


def test_allow_unknown_dependency(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="test_one")
    def test_one(assert_freeze: FreezeAssertion) -> None:
        assert True

    # Reference to an asset from another test that's not in this collection
    @pytest.mark.freeze(uses=["test_three"])
    def test_two(assert_freeze: FreezeAssertion) -> None:
        assert True
    """)

    # Act: dependencies that aren't part of the collection are ignored.
    result = pytester.runpytest()

    # Assert
    result.assert_outcomes(passed=2)


def test_cyclical_dependency(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="test_one", uses=["test_two"])
    def test_one(assert_freeze: FreezeAssertion) -> None:
        assert True

    @pytest.mark.freeze(id="test_two", uses=["test_one"])
    def test_two(assert_freeze: FreezeAssertion) -> None:
        assert True
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "--tb=line")

    # Assert
    result.stdout.re_match_lines(
        [r".*Cycle detected in freeze test dependencies: \[.*"]
    )


def test_topological_sort_via_fixture_uses(pytester: Pytester, tmp_path: Path) -> None:
    """Dependencies declared with ``@use_freeze_asset`` on fixtures drive ordering."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_one")
    def needs_one(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    @pytest.fixture
    @use_freeze_asset(id="test_two")
    def needs_two(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    @pytest.fixture
    def needs_one_and_two(needs_one: str, needs_two: str) -> tuple[str, str]:
        return needs_one, needs_two

    @pytest.mark.freeze
    def test_three(
        assert_freeze: FreezeAssertion, needs_one_and_two: tuple[str, str]
    ) -> None:
        assert True

    @pytest.mark.freeze(id="test_two")
    def test_two(assert_freeze: FreezeAssertion, needs_one: str) -> None:
        assert_freeze("two")

    @pytest.mark.freeze(id="test_one")
    def test_one(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("one")
    """)

    result = pytester.runpytest("--freeze-update", "-v")

    stdout = result.stdout.str()
    ordered_lines = [line for line in stdout.splitlines() if "PASSED" in line]
    assert "test_one" in ordered_lines[0]
    assert "test_two" in ordered_lines[1]
    assert "test_three" in ordered_lines[2]


def test_cyclical_dependency_via_fixture_uses(
    pytester: Pytester, tmp_path: Path
) -> None:
    """A cycle formed by a fixture-derived edge is still detected."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_two")
    def needs_two(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    # test_one declares uses=["test_two"] via its fixture; test_two declares
    # uses=["test_one"] via the marker -> cycle.
    @pytest.mark.freeze(id="test_one")
    def test_one(assert_freeze: FreezeAssertion, needs_two: str) -> None:
        assert True

    @pytest.mark.freeze(id="test_two", uses=["test_one"])
    def test_two(assert_freeze: FreezeAssertion) -> None:
        assert True
    """)

    result = pytester.runpytest("--freeze-update", "--tb=line")

    result.stdout.re_match_lines(
        [r".*Cycle detected in freeze test dependencies: \[.*"]
    )


def test_fixture_override_drops_use_freeze_asset(
    pytester: Pytester, tmp_path: Path
) -> None:
    """No dependency is used if a fixture that declares the dependency is overridden by
    a fixture without ``@use_freeze_asset``."""
    pytester.makeconftest(f"""
    from pathlib import Path
    import pytest
    from pytest_freeze import (
        CentralAssetStorage,
        FreezeAssetRef,
        InRepoFreezeContext,
        use_freeze_asset,
        register_context,
    )
    from pytest_freeze.comparators.string import StringComparator

    def pytest_freeze_configure() -> None:
        register_context(
            "in-repo",
            InRepoFreezeContext,
            storage=CentralAssetStorage(path=Path({str(tmp_path)!r})),
        )

    # Fixture with dependency that implies test_one must run before test_two.
    @pytest.fixture
    @use_freeze_asset(id="test_one")
    def shared(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)
    """)
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    # Local override drops the @use_freeze_asset metadata.
    @pytest.fixture
    def shared() -> None:
        return None

    # Uses mark implies test_one must run before test_two.
    @pytest.mark.freeze(id="test_one", uses=["test_two"])
    def test_one(assert_freeze: FreezeAssertion) -> None:
        assert True

    @pytest.mark.freeze(id="test_two")
    def test_two(assert_freeze: FreezeAssertion, shared: None) -> None:
        assert True
    """)

    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)


def test_mixed_marker_and_fixture_chain_orders_correctly(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Mixed marker + fixture chain across three freeze tests is ordered correctly.

    Chain:
        test_a produces asset
        test_b reads test_a directly (marker `uses`) and produces its own asset
        fixture_b reads test_b's asset (`@use_freeze_asset`)
        fixture_c reads fixture_b (transitive)
        test_c uses fixture_c and produces an asset

    Expected execution order: test_a, test_b, test_c.
    """
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, FreezeContext, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_b")
    def fixture_b(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    @pytest.fixture
    def fixture_c(fixture_b: str) -> str:
        return fixture_b + "/c"

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("a-value")

    @pytest.mark.freeze(id="test_b", uses=["test_a"])
    def test_b(assert_freeze: FreezeAssertion, freeze_context: FreezeContext) -> None:
        ref = FreezeAssetRef(freeze_context=freeze_context, test_id="test_a")
        a = StringComparator.load_asset(ref, prefer_new=False)
        assert_freeze(a + "/b")

    @pytest.mark.freeze(id="test_c")
    def test_c(assert_freeze: FreezeAssertion, fixture_c: str) -> None:
        assert_freeze(fixture_c)
    """)

    result = pytester.runpytest("--freeze-update", "-v")
    result.assert_outcomes(passed=3)

    # Verify execution order: A before B before C.
    stdout = result.stdout.str()
    ordered_lines = [line for line in stdout.splitlines() if "PASSED" in line]
    assert "test_a" in ordered_lines[0]
    assert "test_b" in ordered_lines[1]
    assert "test_c" in ordered_lines[2]


def test_use_freeze_asset_missing_asset_pointer_param_raises(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Decorating a fixture without an ``asset_pointer`` parameter is a TypeError."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion, use_freeze_asset

    @pytest.fixture
    @use_freeze_asset(id="test_one")
    def bad() -> None:
        return None

    @pytest.mark.freeze
    def test_two(assert_freeze: FreezeAssertion, bad: None) -> None:
        assert True
    """)

    result = pytester.runpytest("--freeze-update")
    result.stdout.re_match_lines(
        [
            r".*requires the wrapped fixture to declare a parameter named 'asset_pointer'.*"
        ]
    )


def test_use_freeze_asset_existing_freeze_context_param_raises(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Decorating a fixture that already has ``freeze_context`` is a TypeError."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, FreezeContext, use_freeze_asset

    @pytest.fixture
    @use_freeze_asset(id="test_one")
    def bad(asset_pointer: FreezeAssetRef, freeze_context: FreezeContext) -> None:
        return None

    @pytest.mark.freeze
    def test_two(assert_freeze: FreezeAssertion, bad) -> None:
        assert True
    """)

    result = pytester.runpytest("--freeze-update")
    result.stdout.re_match_lines(
        [
            r".*cannot wrap a fixture that already declares a 'freeze_context' parameter.*"
        ]
    )


def test_use_freeze_asset_above_fixture_raises(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Decorator order is enforced: ``@use_freeze_asset`` must sit below ``@pytest.fixture``."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion, use_freeze_asset

    @use_freeze_asset(id="test_one")
    @pytest.fixture
    def bad(asset_pointer) -> None:
        return None

    @pytest.mark.freeze
    def test_two(assert_freeze: FreezeAssertion, bad: None) -> None:
        assert True
    """)

    result = pytester.runpytest("--freeze-update")
    result.stdout.re_match_lines(
        [r".*@use_freeze_asset must be applied below @pytest.fixture.*"]
    )


def _make_context_scoped_shared_id_tests(*, producer_a_value: str) -> str:
    return f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="shared")
    def shared_asset(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    @pytest.mark.freeze(context="ctx-a")
    def test_consumer(assert_freeze: FreezeAssertion, shared_asset: str) -> None:
        assert_freeze(f"consumed:{{shared_asset}}")

    @pytest.mark.freeze(id="upstream", context="ctx-a")
    def test_upstream(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("upstream")

    @pytest.mark.freeze(id="shared", context="ctx-a", uses=["upstream"])
    def test_producer_ctx_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({producer_a_value!r})

    @pytest.mark.freeze(id="shared", context="ctx-b")
    def test_producer_ctx_b(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("produced-b")
    """


def test_context_scoped_shared_id_ordering(pytester: Pytester, tmp_path: Path) -> None:
    """Active-context producer runs before consumer when an inactive-context producer
    shares the same freeze ID and is collected later."""
    ctx_a_dir = tmp_path / "ctx-a"
    ctx_b_dir = tmp_path / "ctx-b"
    pytester.makeconftest(f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "ctx-a",
            InRepoFreezeContext,
            storage=CentralAssetStorage(path=Path({str(ctx_a_dir)!r})),
        )
        register_context(
            "ctx-b",
            InRepoFreezeContext,
            storage=CentralAssetStorage(path=Path({str(ctx_b_dir)!r})),
        )
    """)
    pytester.makepyfile(
        _make_context_scoped_shared_id_tests(producer_a_value="initial")
    )

    result = pytester.runpytest("--freeze-update", "--freeze-context", "ctx-a", "-v")
    result.assert_outcomes(passed=3, skipped=1)

    stdout = result.stdout.str()
    ordered_lines = [line for line in stdout.splitlines() if "PASSED" in line]
    assert "test_upstream" in ordered_lines[0]
    assert "test_producer_ctx_a" in ordered_lines[1]
    assert "test_consumer" in ordered_lines[2]

    # Updating the active-context producer regenerates the consumer in a single pass
    # instead of reading the stale asset.
    pytester.makepyfile(
        _make_context_scoped_shared_id_tests(producer_a_value="updated-value")
    )
    result = pytester.runpytest("--freeze-update", "--freeze-context", "ctx-a")
    result.assert_outcomes(passed=3, skipped=1)

    result = pytester.runpytest("--freeze-context", "ctx-a")
    result.assert_outcomes(passed=3, skipped=1)


def test_duplicate_test_id_in_active_context_raises(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Two tests sharing a freeze ID in the active context raise ValueError."""
    ctx_a_dir = tmp_path / "ctx-a"
    ctx_b_dir = tmp_path / "ctx-b"
    pytester.makeconftest(f"""
    from pathlib import Path
    from pytest_freeze import CentralAssetStorage, InRepoFreezeContext, register_context

    def pytest_freeze_configure() -> None:
        register_context(
            "ctx-a",
            InRepoFreezeContext,
            storage=CentralAssetStorage(path=Path({str(ctx_a_dir)!r})),
        )
        register_context(
            "ctx-b",
            InRepoFreezeContext,
            storage=CentralAssetStorage(path=Path({str(ctx_b_dir)!r})),
        )
    """)
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="shared", context="ctx-a")
    def test_first(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("first")

    @pytest.mark.freeze(id="shared", context=["ctx-a", "ctx-b"])
    def test_second(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("second")
    """)

    # In ctx-a both tests are active -> collision
    result_a = pytester.runpytest(
        "--freeze-update", "--freeze-context", "ctx-a", "--tb=line"
    )
    assert result_a.ret != 0
    result_a.stdout.re_match_lines(
        [r".*Duplicate freeze test ID 'shared' in context 'ctx-a'.*"]
    )

    # In ctx-b only test_second is active -> valid
    result_b = pytester.runpytest("--freeze-update", "--freeze-context", "ctx-b")
    result_b.assert_outcomes(passed=1, skipped=1)


def test_non_freeze_tests_ignored_for_id_collision_and_registration(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Ordinary non-freeze tests neither fail on colliding sanitized IDs nor overwrite
    freeze-test ID registrations."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    # Sanitized IDs both map to "...{a.b}", which is fine for non-freeze tests.
    @pytest.mark.parametrize("path", ["a/b", "a.b"], ids=["a/b", "a.b"])
    def test_ordinary_parametrized(path: str) -> None:
        assert len(path) == 3

    @pytest.mark.freeze(uses=["shared"])
    def test_consumer(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("consumed")

    @pytest.mark.freeze(id="upstream")
    def test_upstream(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("upstream")

    @pytest.mark.freeze(id="shared", uses=["upstream"])
    def test_producer(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("produced")

    # Collected after test_producer; must not overwrite all_test_ids["shared"].
    @pytest.mark.freeze(id="shared")
    def test_ordinary_with_marker() -> None:
        assert True
    """)

    result_update = pytester.runpytest("--freeze-update", "-v")
    result_update.assert_outcomes(passed=3, skipped=3)
    ordered_lines = [
        line for line in result_update.stdout.str().splitlines() if "PASSED" in line
    ]
    assert "test_upstream" in ordered_lines[0]
    assert "test_producer" in ordered_lines[1]
    assert "test_consumer" in ordered_lines[2]

    result_normal = pytester.runpytest()
    result_normal.assert_outcomes(passed=6)
