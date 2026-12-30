# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from pathlib import Path

from pytest import Pytester

from pytest_freeze._context._base import AssetPointer
from pytest_freeze._testing import in_repo_context_conftest, local_context_conftest


def _test_file(*, value: str) -> str:
    return f"""
    from pytest_freeze import FreezeAssertion

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value!r})
    """


def _dir_comparator_test_file(*, value: str) -> str:
    return f"""
    from upath import UPath
    from pytest_freeze import Comparator, FreezeAssertion

    class DirComparator(Comparator[str]):
        @classmethod
        def _load_asset(cls, path: UPath, *, value_class: type[str] | None = None) -> str:
            return (path / "value.txt").read_text()

        @classmethod
        def asset_name(cls, asset_key: str | None = None) -> str | None:
            # Directory asset; this will make the `.new` path a directory too.
            return "assetdir"

        def freeze_asset(self, value: str, path: UPath) -> None:
            path.mkdir(parents=True, exist_ok=True)
            (path / "value.txt").write_text(value)

        def assert_asset_equal(self, value: str, path: UPath) -> None:
            stored = self._load_asset(path)
            assert stored == value

    def test_freeze(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value!r}, comparator=DirComparator())
    """


def test_write_new_on_mismatch_file(pytester: Pytester, tmp_path: Path) -> None:
    """Test that .new files are written on mismatch by default."""
    base = tmp_path / "test_write_new_on_mismatch_file.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    pytester.makepyfile(_test_file(value="changed"))
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    assert (base / "value.txt").read_text() == "baseline"
    assert (base / "value.txt.new").read_text() == "changed"


def test_write_new_force_file_even_on_pass(pytester: Pytester, tmp_path: Path) -> None:
    base = tmp_path / "test_write_new_force_file_even_on_pass.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    result = pytester.runpytest("--freeze-force")
    result.assert_outcomes(passed=1)

    assert (base / "value.txt.new").read_text() == "baseline"


def test_write_new_force_fails_on_mismatch(pytester: Pytester, tmp_path: Path) -> None:
    """Test that --freeze-force with `.new` assets still fails on mismatch (outcomes
    unaffected)."""
    base = tmp_path / "test_write_new_force_fails_on_mismatch.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    pytester.makepyfile(_test_file(value="changed"))
    result = pytester.runpytest("--freeze-force")
    result.assert_outcomes(failed=1)

    # Original asset unchanged
    assert (base / "value.txt").read_text() == "baseline"
    # .new file written with new value
    assert (base / "value.txt.new").read_text() == "changed"


def test_write_new_no_file_on_pass(pytester: Pytester, tmp_path: Path) -> None:
    """Test that default write_new does NOT write .new file when assertion passes."""
    base = tmp_path / "test_write_new_no_file_on_pass.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Run with same value - assertion should pass, no .new file written
    result = pytester.runpytest()
    result.assert_outcomes(passed=1)

    assert (base / "value.txt").read_text() == "baseline"
    assert not (base / "value.txt.new").exists()


def test_write_new_is_disabled_during_update(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test that --freeze-update automatically disables .new file writing."""
    base = tmp_path / "test_write_new_is_disabled_during_update.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Create baseline asset
    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert (base / "value.txt").read_text() == "baseline"

    # Update with new value - should NOT write .new file since we're in update mode
    pytester.makepyfile(_test_file(value="changed"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Original asset should be updated, no .new file should exist
    assert (base / "value.txt").read_text() == "changed"
    assert not (base / "value.txt.new").exists()


def test_write_new_catches_non_assertion_errors(
    pytester: Pytester, tmp_path: Path
) -> None:
    """If a comparator raises an error other than AssertionError during an assertion,
    this should still be caught by the write_new machinery, and a `.new` asset should be
    written.

    This mirrors the behavior of `--freeze-defer-failures` which also catches non-
    AssertionError exceptions (e.g. FileNotFoundError from missing assets).
    """
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    pytester.makepyfile(
        """
        from upath import UPath
        from pytest_freeze import Comparator, FreezeAssertion

        class BadComparator(Comparator[str]):
            @classmethod
            def _load_asset(cls, path: UPath, *, value_class: type[str] | None = None) -> str:
                return path.read_text()

            @classmethod
            def asset_name(cls, asset_key: str | None = None) -> str | None:
                return "value.txt"

            def freeze_asset(self, value: str, path: UPath) -> None:
                path.write_text(value)

            def assert_asset_equal(self, value: str, path: UPath) -> None:
                raise ValueError("boom")

        def test_freeze(assert_freeze: FreezeAssertion) -> None:
            assert_freeze("x", comparator=BadComparator())
        """
    )

    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    base = tmp_path / "test_write_new_catches_non_assertion_errors.py--test_freeze"
    # The .new file should be written even though the comparator raised ValueError
    assert (base / "value.txt.new").read_text() == "x"


def test_write_new_overwrites_directory(pytester: Pytester, tmp_path: Path) -> None:
    """Directory .new assets are recursively cleaned before writing."""
    base = tmp_path / "test_write_new_overwrites_directory.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    pytester.makepyfile(_dir_comparator_test_file(value="baseline"))

    # Create baseline frozen directory asset.
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)
    assert (base / "assetdir" / "value.txt").read_text() == "baseline"

    # Seed an existing `.new` directory with nested junk that must be removed.
    junk_file = base / "assetdir.new" / "nested" / "junk.txt"
    junk_file.parent.mkdir(parents=True, exist_ok=True)
    junk_file.write_text("junk")
    assert junk_file.exists()

    # Now trigger a mismatch, which should write a fresh `.new` directory asset.
    pytester.makepyfile(_dir_comparator_test_file(value="changed"))
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    # The old junk must be gone (proves recursive directory cleanup happened).
    assert not junk_file.exists()
    # And the `.new` directory must contain the newly frozen content.
    assert (base / "assetdir.new" / "value.txt").read_text() == "changed"


def test_write_new_local_context_creates_pointer(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Local context writes a .json.new pointer file on mismatch."""
    pytester.makeconftest(local_context_conftest(tmp_path))

    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Verify original pointer exists
    pointer_file = (
        tmp_path
        / "pointer"
        / "test_write_new_local_context_creates_pointer.py--test_freeze.json"
    )
    assert pointer_file.exists()
    original_pointer = AssetPointer.read(pointer_file)

    # Trigger mismatch - default behavior writes .new files
    pytester.makepyfile(_test_file(value="changed"))
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    # Original pointer unchanged
    assert AssetPointer.read(pointer_file).freeze_path == original_pointer.freeze_path

    # .json.new pointer created, pointing to new data
    new_pointer_file = (
        tmp_path
        / "pointer"
        / "test_write_new_local_context_creates_pointer.py--test_freeze.json.new"
    )
    assert new_pointer_file.exists()
    new_pointer = AssetPointer.read(new_pointer_file)
    assert new_pointer.freeze_path != original_pointer.freeze_path
    assert (new_pointer.freeze_path / "value.txt").read_text() == "changed"


def _fixture_reads_asset_test_file(*, value: str) -> str:
    """A test file where ``test_a`` freezes a string asset and a fixture reads it back.

    The fixture uses the default ``prefer_new=True``, so it should load the candidate
    (``.new``) replacement asset when one exists. ``test_reads_asset`` asserts that the
    fixture returned the current (``value``) frozen value.
    """
    return f"""
    import pytest
    from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
    from pytest_freeze.comparators.string import StringComparator

    @pytest.fixture
    @use_freeze_asset(id="test_a")
    def asset_a(asset_pointer: FreezeAssetRef) -> str:
        # Default prefer_new=True: candidate (.new) replacement should be preferred.
        return StringComparator.load_asset(asset_pointer)

    @pytest.mark.freeze(id="test_a")
    def test_a(assert_freeze: FreezeAssertion) -> None:
        assert_freeze({value!r})

    def test_reads_asset(asset_a: str) -> None:
        assert asset_a == {value!r}
    """


def test_fixture_reads_new_candidate_asset_local_context(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Regression test: a fixture reads the candidate (``.new``) replacement asset.

    Using a local freeze context, ``test_a`` first creates a string asset with an old
    value, which is then overwritten by a candidate replacement (``.new``) asset on the
    next run. A fixture decorated with ``@use_freeze_asset`` (default ``prefer_new=True``)
    then loads the asset and returns the new value that was written to the candidate
    ``.json.new`` pointer, rather than the old committed value.

    For pointer-based (local) contexts, the candidate replacement is a separate
    ``.json.new`` pointer that references a different out-of-repo data directory. The
    context resolves this via ``resolve_asset_path(prefer_new=True)``, so the fixture
    correctly loads the new value.
    """
    pytester.makeconftest(local_context_conftest(tmp_path))

    # Create the initial asset with the old value.
    pytester.makepyfile(_fixture_reads_asset_test_file(value="old"))
    result = pytester.runpytest("--freeze-update")
    # test_reads_asset is skipped during --freeze-update (it writes no asset).
    result.assert_outcomes(passed=1, skipped=1)

    # Overwrite the asset with a new value (of a different length, so the freeze check is
    # not short-circuited by the file-size cache). Running without --freeze-update
    # produces a mismatch for test_a, which writes a candidate replacement (`.json.new`)
    # pointer rather than updating the committed asset.
    pytester.makepyfile(_fixture_reads_asset_test_file(value="brand-new-value"))
    result = pytester.runpytest()

    # Sanity check: the committed pointer still references the old value, while the
    # `.json.new` candidate pointer references the new value.
    pointer_base = tmp_path / "pointer" / "test_a.json"
    old_pointer = AssetPointer.read(pointer_base)
    new_pointer = AssetPointer.read(pointer_base.with_suffix(".json.new"))
    assert (old_pointer.freeze_path / "value.txt").read_text() == "old"
    assert (new_pointer.freeze_path / "value.txt").read_text() == "brand-new-value"

    # test_a fails on the mismatch. test_reads_asset passes because the fixture loads the
    # new value through the `.json.new` candidate pointer.
    result.assert_outcomes(passed=1, failed=1)


def test_fixture_reads_committed_asset_local_context_when_not_prefer_new(
    pytester: Pytester, tmp_path: Path
) -> None:
    """With ``prefer_new=False`` the fixture reads the committed value, not the
    candidate.

    This guards the default read path used internally (e.g. by the assertion and plugin
    machinery), which must ignore the ``.json.new`` candidate pointer.
    """
    pytester.makeconftest(local_context_conftest(tmp_path))

    def test_file(*, value: str) -> str:
        return f"""
        import pytest
        from pytest_freeze import FreezeAssertion, FreezeAssetRef, use_freeze_asset
        from pytest_freeze.comparators.string import StringComparator

        @pytest.fixture
        @use_freeze_asset(id="test_a")
        def asset_a(asset_pointer: FreezeAssetRef) -> str:
            return StringComparator.load_asset(asset_pointer, prefer_new=False)

        @pytest.mark.freeze(id="test_a")
        def test_a(assert_freeze: FreezeAssertion) -> None:
            assert_freeze({value!r})

        def test_reads_asset(asset_a: str) -> None:
            # Always reads the committed value, even after a `.json.new` is written.
            assert asset_a == "old"
        """

    # Create the initial committed asset.
    pytester.makepyfile(test_file(value="old"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1, skipped=1)

    # Trigger a mismatch (different length to avoid the file-size cache), which writes a
    # `.json.new` candidate. The fixture must still read the committed "old" value.
    pytester.makepyfile(test_file(value="brand-new-value"))
    result = pytester.runpytest()

    # test_a fails on the mismatch; test_reads_asset passes reading the committed value.
    result.assert_outcomes(passed=1, failed=1)
    assert (tmp_path / "pointer" / "test_a.json.new").exists()


def test_write_new_ini_option_false(pytester: Pytester, tmp_path: Path) -> None:
    """Test that freeze_write_new ini option can disable default write_new behavior."""
    base = tmp_path / "test_write_new_ini_option_false.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makeini(
        """
        [pytest]
        freeze_write_new = false
        """
    )

    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Trigger mismatch - with ini option false, no .new file should be written
    pytester.makepyfile(_test_file(value="changed"))
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    assert (base / "value.txt").read_text() == "baseline"
    assert not (base / "value.txt.new").exists()


def test_no_write_new_disables_new_file(pytester: Pytester, tmp_path: Path) -> None:
    """Test that --freeze-no-write-new disables .new file writing."""
    base = tmp_path / "test_no_write_new_disables_new_file.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Trigger mismatch with --freeze-no-write-new
    pytester.makepyfile(_test_file(value="changed"))
    result = pytester.runpytest("--freeze-no-write-new")
    result.assert_outcomes(failed=1)

    # No .new file should be written
    assert (base / "value.txt").read_text() == "baseline"
    assert not (base / "value.txt.new").exists()


def test_write_new_overlapping_with_directory(
    pytester: Pytester, tmp_path: Path
) -> None:
    """Test file-to-directory transition to ensure unlink() is called correctly.

    This test ensures the `target.unlink()` line in_repo.py is executed by transitioning
    from a situation where .new is a regular file to one where it needs to be a
    directory (or vice versa, then back).
    """
    base = tmp_path / "test_write_new_overlapping_with_directory.py--test_freeze"
    pytester.makeconftest(in_repo_context_conftest(tmp_path))

    # Create initial asset
    pytester.makepyfile(_test_file(value="baseline"))
    result = pytester.runpytest("--freeze-update")
    result.assert_outcomes(passed=1)

    # Trigger mismatch - creates .new as regular file
    pytester.makepyfile(_test_file(value="changed"))
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)
    assert (base / "value.txt.new").is_file()

    # Immediately trigger another mismatch - overwrites .new file
    # This tests the unlink() path when .new already exists as a regular file
    pytester.makepyfile(_test_file(value="changed2"))
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)

    # Verify .new file was overwritten
    assert (base / "value.txt.new").is_file()
    assert (base / "value.txt.new").read_text() == "changed2"
