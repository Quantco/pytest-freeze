# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from pathlib import Path

from pytest import Pytester

from pytest_freeze._testing import in_repo_context_conftest


def test_invalid_context_marker(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(context=123)
    def test_wrong_context_type(assert_freeze: FreezeAssertion) -> None:
        assert True
    """)

    # Act
    result = pytester.runpytest("--tb=line")

    # Assert
    result.stdout.re_match_lines([r".*Invalid `context` value in `freeze` marker.*"])


def test_unknown_context_marker(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(context="unknown")
    def test_wrong_context_type(assert_freeze: FreezeAssertion) -> None:
        assert True
    """)

    # Act
    result = pytester.runpytest("--tb=line")

    # Assert
    result.stdout.re_match_lines([r".*Unknown context\(s\) 'unknown' found for test.*"])


def test_invalid_uses_marker(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(uses=123)
    def test_wrong_uses_type(assert_freeze: FreezeAssertion) -> None:
        assert True
    """)

    # Act
    result = pytester.runpytest("--tb=line")

    # Assert
    result.stdout.re_match_lines([r".*Invalid `uses` value in `freeze` marker.*"])


def test_uses_single_string(pytester: Pytester, tmp_path: Path) -> None:
    """Test that uses marker accepts a single string."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="dependency")
    def test_dependency(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("value")

    @pytest.mark.freeze(uses="dependency")
    def test_uses_string(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("uses dependency")
    """)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=2)


def test_uses_iterable_with_non_string_item(pytester: Pytester, tmp_path: Path) -> None:
    """Test that uses marker rejects iterables containing non-string items."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(uses=["valid_id", 123])
    def test_wrong_item_type(assert_freeze: FreezeAssertion) -> None:
        assert True
    """)

    # Act
    result = pytester.runpytest("--tb=line")

    # Assert
    result.stdout.re_match_lines([r".*Invalid item in `uses`.*expected str.*got int.*"])


def test_custom_id_with_double_dash(pytester: Pytester, tmp_path: Path) -> None:
    """Test that custom freeze id cannot contain '--' separator."""
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="my--custom--id")
    def test_invalid_id(assert_freeze: FreezeAssertion) -> None:
        assert_freeze("test")
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "--tb=line")

    # Assert
    assert result.ret != 0
    result.stdout.re_match_lines([r".*cannot contain '--'.*reserved separator.*"])


def test_custom_id_with_parametrize(pytester: Pytester, tmp_path: Path) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="my_custom_id")
    @pytest.mark.parametrize(
        "value",
        [
            pytest.param("a", id="a"),
            pytest.param("b", id="b"),
            pytest.param("c", id="c"),
        ],
    )
    def test_parametrized(assert_freeze: FreezeAssertion, value: str) -> None:
        assert_freeze(f"value is {value}")
    """)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=3)
    # Check that separate asset directories were created for each parametrization
    assert (tmp_path / "my_custom_id{a}").is_dir()
    assert (tmp_path / "my_custom_id{b}").is_dir()
    assert (tmp_path / "my_custom_id{c}").is_dir()


def test_custom_id_with_multiple_parametrize(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="multi_param")
    @pytest.mark.parametrize("x", [pytest.param(1, id="1"), pytest.param(2, id="2")])
    @pytest.mark.parametrize("y", [pytest.param("a", id="a"), pytest.param("b", id="b")])
    def test_multi_parametrized(assert_freeze: FreezeAssertion, x: int, y: str) -> None:
        assert_freeze(f"x={x}, y={y}")
    """)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=4)
    # Check that separate asset directories were created for each parametrization combo
    assert (tmp_path / "multi_param{a-1}").is_dir()
    assert (tmp_path / "multi_param{a-2}").is_dir()
    assert (tmp_path / "multi_param{b-1}").is_dir()
    assert (tmp_path / "multi_param{b-2}").is_dir()


def test_parametrize_without_explicit_ids_rejected(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="auto_id")
    @pytest.mark.parametrize(
        "value",
        [
            {"a": 1},
            {"b": 2},
        ],
    )
    def test_dict_auto_id(assert_freeze: FreezeAssertion, value: dict) -> None:
        assert_freeze(len(value))
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "-v")

    # Assert
    result.stdout.re_match_lines(
        [
            r".*has parametrize without explicit IDs.*pytest\.param\(\.\.\., id='\.\.\.'.*"
        ]
    )


def test_parametrize_without_explicit_ids_rejected_no_custom_id(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.parametrize("value", [1, 2, 3])
    def test_simple_params(assert_freeze: FreezeAssertion, value: int) -> None:
        assert_freeze(value)
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "-v")

    # Assert
    result.stdout.re_match_lines(
        [
            r".*has parametrize without explicit IDs.*pytest\.param\(\.\.\., id='\.\.\.'.*"
        ]
    )


def test_parametrize_with_explicit_ids_no_custom_freeze_id(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param(1, id="one"),
            pytest.param(2, id="two"),
            pytest.param(3, id="three"),
        ],
    )
    def test_params_with_ids(assert_freeze: FreezeAssertion, value: int) -> None:
        assert_freeze(value)
    """)

    # Act
    result = pytester.runpytest("--freeze-update")

    # Assert
    result.assert_outcomes(passed=3)
    # Check that asset directories include the parametrization in the default test ID
    base_id = "test_parametrize_with_explicit_ids_no_custom_freeze_id.py--test_params_with_ids"
    assert (tmp_path / f"{base_id}{{one}}").is_dir()
    assert (tmp_path / f"{base_id}{{two}}").is_dir()
    assert (tmp_path / f"{base_id}{{three}}").is_dir()


def test_parametrize_id_with_double_dash_rejected(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param(1, id="valid"),
            pytest.param(2, id="invalid--id"),
        ],
    )
    def test_invalid_param_id(assert_freeze: FreezeAssertion, value: int) -> None:
        assert_freeze(value)
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "-v")

    # Assert
    result.stdout.re_match_lines(
        [r".*has parametrize with invalid ID.*must not contain '--'.*"]
    )


def test_parametrize_with_partial_explicit_ids_rejected(
    pytester: Pytester, tmp_path: Path
) -> None:
    # Arrange
    pytester.makeconftest(in_repo_context_conftest(tmp_path))
    pytester.makepyfile("""
    import pytest
    from pytest_freeze import FreezeAssertion

    @pytest.mark.freeze(id="partial_ids")
    @pytest.mark.parametrize(
        "value",
        [
            pytest.param(1, id="one"),
            2,  # Missing explicit ID
            pytest.param(3, id="three"),
        ],
    )
    def test_partial_ids(assert_freeze: FreezeAssertion, value: int) -> None:
        assert_freeze(value)
    """)

    # Act
    result = pytester.runpytest("--freeze-update", "-v")

    # Assert
    result.stdout.re_match_lines(
        [r".*has parametrize without explicit IDs.*Parameter at index 1 is missing.*"]
    )
