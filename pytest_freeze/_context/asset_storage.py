# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import glob
import inspect
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from pytest_freeze._context.test_file_mapping import get_test_file_path

if TYPE_CHECKING:
    import pytest

    from pytest_freeze._context._base import FreezeContext


def validate_subdir(subdir: str) -> None:
    """Ensure ``subdir`` is a single directory name, as nested subdirs are unsupported.

    Raises:
        ValueError: If ``subdir`` contains a path separator or is a traversal segment.
    """
    if "/" in subdir or "\\" in subdir or subdir in ("", ".", ".."):
        raise ValueError(
            "subdir must be a single directory name (not empty, '.' or '..') and must "
            "not contain path separators ('/' or '\\\\'); got "
            f"'{subdir}'."
        )


def _testpath_dirs(config: pytest.Config) -> tuple[Path, ...]:
    return tuple(
        (
            # `testpaths` may also match test files
            (config.rootpath / match).parent
            if (config.rootpath / match).is_file()
            else config.rootpath / match
        )
        for pattern in config.getini("testpaths")
        for match in sorted(
            glob.glob(pattern, root_dir=config.rootpath, recursive=True)
        )
    )


class AssetStorage(ABC):
    """Base class for asset storage configuration."""

    def map_test_id(self, test_id: str) -> str:
        """Map a test ID to the name used for assets/pointers within the storage
        directory.

        The default implementation returns the test ID unchanged. Override this method
        or use the ``map_test_id_fn`` parameter on ``TestLocalAssetStorage`` to customize
        the mapping, e.g. to produce shorter asset paths.

        Args:
            test_id: The ID of the test.

        Returns:
            The name used for the test's assets or pointer files.
        """
        return test_id

    def configure(self, config: pytest.Config) -> None:
        """Configure the storage from the pytest config.

        Called for the storage of each registered context after the
        `pytest_freeze_configure` hook, since storages are created before the config is
        reachable. The default implementation does nothing.

        Args:
            config: The pytest config.
        """

    @abstractmethod
    def asset_dir(self, test_id: str, context_class: type[FreezeContext]) -> Path:
        """Get the directory where assets/pointers are stored for the test with the
        given ID.

        Args:
            test_id: The test ID to resolve the directory for.
            context_class: What type of context is requesting the directory. Used to
                guide the search when the test file location cannot be determined
                directly. `InRepoFreezeContext` (assets stored as directories) or
                S3/LocalFreezeContext (assets stored as JSON pointers).

        Returns:
            The directory path.
        """


@dataclass()
class CentralAssetStorage(AssetStorage):
    """Store assets in a central directory within the repository.

    Attributes:
        path: The directory where all assets or pointer files are stored.
    """

    path: Path

    def asset_dir(self, test_id: str, context_class: type[FreezeContext]) -> Path:
        return self.path


@dataclass
class TestLocalAssetStorage(AssetStorage):
    """Store assets in a subdirectory next to each test file.

    Tests that were not collected are located by their test ID or, failing that, by
    scanning the scan roots for existing assets.

    The scan roots must contain all tests that use assets. They are the directory of the
    `conftest.py` that instantiated this class or, if it was instantiated elsewhere,
    pytest's `testpaths`.

    Attributes:
        subdir: The name of the subdirectory next to each test file. Must be a single
            directory name.
        map_test_id_fn: Optional callable to map test IDs to shorter asset names, e.g.
            [`stem_test_id`][pytest_freeze.stem_test_id]. When set, overrides the
            default `map_test_id` behavior.

    Raises:
        ValueError: If ``subdir`` is not a single directory name.
    """

    # Ensure pytest does not see this as a test class
    __test__ = False

    subdir: str = "_expectation"
    map_test_id_fn: Callable[[str], str] | None = None
    #: The directory of the `conftest.py` that instantiated this class, if any.
    _conftest_dir: Path | None = field(init=False, default=None, compare=False)
    #: The pytest rootdir, which node IDs are relative to.
    _rootpath: Path | None = field(init=False, default=None, repr=False, compare=False)
    #: The directories matched by pytest's `testpaths`.
    _testpaths: tuple[Path, ...] = field(
        init=False, default=(), repr=False, compare=False
    )

    def map_test_id(self, test_id: str) -> str:
        if self.map_test_id_fn is not None:
            return self.map_test_id_fn(test_id)
        return test_id

    def configure(self, config: pytest.Config) -> None:
        """Read the pytest rootdir and `testpaths`, which are needed to locate tests.

        Args:
            config: The pytest config.
        """
        self._rootpath = config.rootpath
        self._testpaths = _testpath_dirs(config)

    def __post_init__(self) -> None:
        validate_subdir(self.subdir)
        # Walk up the call stack to find the first conftest.py frame
        caller_frame = inspect.currentframe()
        while caller_frame is not None:
            filename = caller_frame.f_code.co_filename
            if filename.endswith("conftest.py"):
                self._conftest_dir = Path(filename).parent
                # Until configured, e.g. when not registered via `register_context`
                self._rootpath = self._conftest_dir
                break
            caller_frame = caller_frame.f_back

    def _resolve_scan_roots(self) -> tuple[Path, ...]:
        if self._conftest_dir is not None:
            return (self._conftest_dir,)
        return self._testpaths

    def asset_dir(self, test_id: str, context_class: type[FreezeContext]) -> Path:
        # Tier 1: Look up in the mapping (populated during test collection)
        test_file_path = get_test_file_path(test_id)
        if test_file_path is not None:
            return test_file_path.parent / self.subdir

        # Tier 2: Try to reconstruct from test ID
        # Test ID format is typically "path.to.test_file.py--test_name"
        reconstructed = self._reconstruct_from_test_id(test_id)
        if reconstructed is not None:
            return reconstructed.parent / self.subdir

        # Tier 3: Scan for existing assets matching the test ID
        return self._scan_for_asset_dir(test_id, context_class)

    def _reconstruct_from_test_id(self, test_id: str) -> Path | None:
        """Try to reconstruct the test file path from the test ID.

        Default test IDs have format "path.to.file.py--test_name" where slashes
        in the original path are replaced with dots. All dots except the last one
        (file extension) are converted back to slashes.

        Args:
            test_id: The test ID to parse.

        Returns:
            The resolved test file path, or None if reconstruction fails or
            the file doesn't exist.
        """
        if "--" not in test_id:
            # Custom IDs do not contain "--", so this check prevents us from
            # trying to parse them and potentially misinterpreting the format.
            return None

        path_part = test_id.split("--")[0]

        # Find the last dot (file extension) and convert all others to slashes
        last_dot = path_part.rfind(".")
        if last_dot == -1:
            return None

        path_without_ext = path_part[:last_dot]
        ext = path_part[last_dot:]
        relative_path = path_without_ext.replace(".", "/") + ext

        if self._rootpath is None:
            return None
        # Node IDs, and thus default test IDs, are relative to the rootdir
        candidate = self._rootpath / relative_path

        return candidate if candidate.is_file() else None

    def _scan_for_asset_dir(
        self, test_id: str, context_class: type[FreezeContext]
    ) -> Path:
        """Scan all scan roots for asset directories containing assets for the given
        test ID.

        Args:
            test_id: The test ID to search for.
            context_class: What type of context to search for. `InRepoFreezeContext`
                (asset directories) or S3/LocalFreezeContext (JSON pointer files).

        Returns:
            The asset directory containing the assets or pointer files.

        Raises:
            FileNotFoundError: If no matching assets are found.
            ValueError: If assets are found in multiple directories (ambiguous).
        """
        mapped = self.map_test_id(test_id)
        scan_roots = self._resolve_scan_roots()
        if not scan_roots:
            raise FileNotFoundError(
                f"Cannot resolve asset directory for test ID '{test_id}': there are no "
                "directories to scan for assets. Either instantiate "
                "TestLocalAssetStorage in a `conftest.py` whose directory contains all "
                "tests that use assets, or list these tests in pytest's `testpaths`."
            )
        candidates = {
            candidate
            for root in scan_roots
            for candidate in context_class.scan_asset_directories(
                root=root, subdir=self.subdir, test_id=mapped
            )
        }

        mapped_hint = f" (mapped to '{mapped}')" if mapped != test_id else ""
        if len(candidates) == 0:
            raise FileNotFoundError(
                f"Cannot resolve asset directory for test ID '{test_id}'"
                f"{mapped_hint}: no assets found in '{self.subdir}/' "
                f"directories under {[str(root) for root in scan_roots]}."
            )
        if len(candidates) > 1:
            raise ValueError(
                f"Ambiguous asset directory for test ID '{test_id}'"
                f"{mapped_hint}: found assets in multiple directories: "
                f"{sorted(candidates)}. To resolve, try changing the test ID"
                f" or adjusting the map_test_id mapping to produce unique "
                f"names within the scan roots."
            )

        return candidates.pop()


def stem_test_id(test_id: str) -> str:
    """Map a default test ID to use only the filename (without extension) instead of the
    full path.

    Transforms ``"path.to.test_file.py--test_name"`` to ``"test_file--test_name"``.
    Custom test IDs (without ``"--"``) are returned unchanged. Pass this function as
    ``map_test_id_fn`` to [`TestLocalAssetStorage`][pytest_freeze.TestLocalAssetStorage].

    Args:
        test_id: The test ID to map.

    Returns:
        The mapped test ID.
    """
    if "--" not in test_id:
        return test_id

    path_part, rest = test_id.split("--", 1)
    last_dot = path_part.rfind(".")
    if last_dot == -1:
        return test_id

    path_without_ext = path_part[:last_dot]
    # The filename is the last segment (dots are path separators)
    last_sep = path_without_ext.rfind(".")
    filename = path_without_ext[last_sep + 1 :]

    return f"{filename}--{rest}"
