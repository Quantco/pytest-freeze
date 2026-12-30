# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause
"""Tests for dependent freeze tests where test B reads test A's asset."""

from pathlib import Path

from pytest import Pytester

from pytest_freeze._testing import in_repo_context_conftest


def _make_tests(*, value_a: str) -> str:
    """Generate test file where A creates asset and B reads it and freezes a derived
    value."""
    return f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, FreezeContext
    from pytest_freeze.comparators.string import StringComparator

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value_a!r})

    @pytest.mark.freeze(uses=["test_a"])
    def test_b(assert_freeze: FreezeAssertion, freeze_context: FreezeContext) -> None:
        # Use prefer_new=False to test that B reads the committed asset, not .new
        ref = FreezeAssetRef(freeze_context=freeze_context, test_id="test_a")
        content = StringComparator.load_asset(ref, prefer_new=False)
        assert_freeze(f"{{content}}")
    """


def test_dependent_test_uses_committed_asset_not_new(
    pytester: Pytester, tmp_path: Path
) -> None:
    """When A fails and writes .new, B still uses the committed asset."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Initial run: create assets
    pytester.makepyfile(_make_tests(value_a="initial"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # Change A to produce different value (different file size to avoid caching)
    # B still reads the committed asset, so B passes
    pytester.makepyfile(_make_tests(value_a="changed1"))
    result = pytester.runpytest()

    # A fails (mismatch with committed "initial"), B passes (reads committed asset)
    result.assert_outcomes(passed=1, failed=1)


def test_dependent_test_after_update(pytester: Pytester, tmp_path: Path) -> None:
    """With --freeze-update, both tests pass after A's asset is updated."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Initial run: create assets
    pytester.makepyfile(_make_tests(value_a="initial"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # Change A's value (different file size to avoid caching)
    pytester.makepyfile(_make_tests(value_a="changed1"))
    result = pytester.runpytest("--freeze-update")

    # Both pass: A updates its asset, B reads the updated asset and updates its own
    result.assert_outcomes(passed=2)


def _make_tests_with_fixture(*, value_a: str) -> str:
    """Generate test file where A creates an asset and B reads it via a fixture, where
    the dependency is defined on test B."""
    return f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, FreezeContext
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    def asset_b(freeze_context: FreezeContext) -> str:
        ref = FreezeAssetRef(freeze_context=freeze_context, test_id="test_a")
        return StringComparator.load_asset(ref, prefer_new=False)

    # Define test_b first so that default collection order would be wrong
    @pytest.mark.freeze(uses=["test_a"])
    def test_b(assert_freeze: FreezeAssertion, asset_b: str) -> None:
        assert_freeze(f"{{asset_b}}")

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value_a!r})
    """


def test_dependent_test_via_fixture_without_decorator(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Asset updates work with dependencies through a fixture that is not decorated with
    `@use_freeze_asset`, but has a `uses` marker."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Initial run: create assets
    pytester.makepyfile(_make_tests_with_fixture(value_a="initial"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # Change A's value and update assets once
    pytester.makepyfile(_make_tests_with_fixture(value_a="changed1"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # After the update, both tests pass.
    result = pytester.runpytest()
    result.assert_outcomes(passed=2)


def _make_tests_with_use_freeze_asset_fixture(*, value_a: str) -> str:
    """B reads A's asset through a fixture decorated with ``@use_freeze_asset``.

    The dependency lives on the fixture, not on ``test_b``.
    """
    return f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_a")
    def asset_b(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    # Define test_b first so that default collection order would be wrong
    @pytest.mark.freeze
    def test_b(assert_freeze: FreezeAssertion, asset_b: str) -> None:
        assert_freeze(f"{{asset_b}}")

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value_a!r})
    """


def test_dependent_test_via_fixture_with_decorator(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Asset updates work with dependencies through a fixture that is decorated with
    `@use_freeze_asset` instead of a `uses` marker."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Initial run: create assets
    pytester.makepyfile(_make_tests_with_use_freeze_asset_fixture(value_a="initial"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # Change A's value and update assets once
    pytester.makepyfile(_make_tests_with_use_freeze_asset_fixture(value_a="changed1"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # After the update, both tests pass.
    result = pytester.runpytest()
    result.assert_outcomes(passed=2)


def _make_tests_transitive(*, value_a: str) -> str:
    """B uses a fixture that depends on another fixture decorated with
    ``@use_freeze_asset``."""
    return f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_a")
    def asset_a(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    @pytest.fixture
    def derived(asset_a: str) -> str:
        return asset_a + "!"

    # Define test_b first so that default collection order would be wrong
    @pytest.mark.freeze
    def test_b(assert_freeze: FreezeAssertion, derived: str) -> None:
        assert_freeze(derived)

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value_a!r})
    """


def test_fixture_use_freeze_asset_transitive(
    pytester: Pytester, tmp_path: Path
) -> None:
    """A test that uses a fixture which uses a fixture that depends on a freeze test is
    updated correctly."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Initial run: create assets
    pytester.makepyfile(_make_tests_transitive(value_a="initial"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # Change A's value and update assets once
    pytester.makepyfile(_make_tests_transitive(value_a="changed1"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)

    # After the update, both tests pass.
    result = pytester.runpytest()
    result.assert_outcomes(passed=2)


def _make_tests_combined_with_marker(*, value_a: str) -> str:
    """Marker-based ``uses`` and fixture-based ``@use_freeze_asset`` work together, also
    with duplications."""
    return f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, FreezeContext, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_a")
    def asset_a(asset_pointer: FreezeAssetRef) -> str:
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    # Define test_c first so that default collection order would be wrong.
    # Marker declares test_b directly; fixture decorator declares test_a.
    # Also re-declares test_a via the marker to verify dedup.
    @pytest.mark.freeze(uses=["test_a", "test_b"])
    def test_c(
        assert_freeze: FreezeAssertion,
        asset_a: str,
        freeze_context: FreezeContext,
    ) -> None:
        ref_b = FreezeAssetRef(freeze_context=freeze_context, test_id="test_b")
        b = StringComparator.load_asset(ref_b, prefer_new=False)
        assert_freeze(asset_a + "/" + b)

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value_a!r})

    @pytest.mark.freeze(id="test_b")
    def test_b(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("b-value")
    """


def test_fixture_use_freeze_asset_combined_with_marker(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Marker-based ``uses`` and fixture-based ``@use_freeze_asset`` compose without
    issues, even when both declare the same test ID."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Initial run: create assets
    pytester.makepyfile(_make_tests_combined_with_marker(value_a="a-value"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=3)

    # Change A's value and update assets once
    pytester.makepyfile(_make_tests_combined_with_marker(value_a="changed1"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=3)

    # After the update, all tests pass.
    result = pytester.runpytest()
    result.assert_outcomes(passed=3)


def test_use_freeze_asset_passes_through_other_fixtures(
    pytester: Pytester, tmp_path: Path
) -> None:
    """A decorated fixture can request other fixtures alongside ``asset_pointer``."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    from pathlib import Path
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_a")
    def asset_a(asset_pointer: FreezeAssetRef, tmp_path: Path) -> str:
        # tmp_path is a real pytest fixture, not touched by the decorator.
        assert isinstance(tmp_path, Path)
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello")

    @pytest.mark.freeze
    def test_b(assert_freeze: FreezeAssertion, asset_a: str) -> None:
        assert asset_a == "hello"
    """)

    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)


def test_use_freeze_asset_generator_fixture(pytester: Pytester, tmp_path: Path) -> None:
    """A generator fixture decorated with ``@use_freeze_asset`` runs setup/teardown."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    teardown_marker = tmp_path / "teardown.txt"
    pytester.makepyfile(f"""
    import pytest
    from pathlib import Path
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_a")
    def asset_a(asset_pointer: FreezeAssetRef):
        value = StringComparator.load_asset(asset_pointer, prefer_new=False)
        yield value
        Path({str(teardown_marker)!r}).write_text(value)

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("hello")

    @pytest.mark.freeze
    def test_b(assert_freeze: FreezeAssertion, asset_a: str) -> None:
        assert asset_a == "hello"
    """)

    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)
    assert teardown_marker.read_text() == "hello"


def test_use_freeze_asset_with_asset_key(pytester: Pytester, tmp_path: Path) -> None:
    """`asset_key` propagates into the constructed ``FreezeAssetRef``."""
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("first", asset_key="k1")
        assert_freeze("second", asset_key="k2")

    @pytest.fixture
    @use_freeze_asset(id="test_a", asset_key="k2")
    def value_k2(asset_pointer: FreezeAssetRef) -> str:
        assert asset_pointer.asset_key == "k2"
        return StringComparator.load_asset(asset_pointer, prefer_new=False)

    @pytest.mark.freeze
    def test_b(assert_freeze: FreezeAssertion, value_k2: str) -> None:
        assert value_k2 == "second"
    """)

    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=2)
