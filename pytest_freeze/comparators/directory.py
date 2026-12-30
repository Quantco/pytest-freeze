# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from upath import UPath

from pytest_freeze._utils import path_to_string

from ._base import Comparator

# Type alias for paths that can be either UPath or Path
AnyPath = UPath | Path


@dataclass
class DirectoryComparator(Comparator[AnyPath]):
    """Comparator for directories containing text and binary files.

    This comparator recursively compares two directories, supporting both local file systems
    and remote storage (e.g., S3) via UPath. It can apply replacers to text file contents
    during comparison and allows specifying files that are expected to be missing or added
    relative to the frozen directory. Binary files are compared by byte-equivalence.

    Attributes:
        replacers: A mapping of glob patterns to replacer functions. Patterns are
            matched against relative paths from the directory root (e.g., "subdir/*.json").
            When comparing files, if a file's relative path matches a pattern, the
            corresponding replacer function is applied to both the frozen and generated
            file content before comparison. If multiple patterns match, all corresponding
            replacers are applied in definition order. This is useful for ignoring
            non-deterministic content (e.g., timestamps, UUIDs) that is expected to differ
            between test runs.
            Note: Replacers are only applied during comparison, not when freezing assets.
            Example: ``{"*.json": lambda s: re.sub(r'"timestamp": ".*"', '"timestamp": "..."', s)}``
        expected_missing_files: Set of glob patterns matched against relative paths for
            files that are expected to be present in the frozen directory but absent from
            the generated directory.
        expected_added_files: Set of glob patterns matched against relative paths for
            files that are expected to be present in the generated directory but absent
            from the frozen directory.

    Example:
        >>> comparator = DirectoryComparator(
        ...     replacers={"logs/*.log": lambda s: re.sub(r"\\d{4}-\\d{2}-\\d{2}", "DATE", s)},
        ...     expected_missing_files={"config/optional.yaml"},
        ...     expected_added_files={"**/*.log", "cache.db"},
        ... )
    """

    replacers: dict[str, Callable[[str], str]] = field(default_factory=dict)
    expected_missing_files: set[str] = field(default_factory=set)
    expected_added_files: set[str] = field(default_factory=set)

    @classmethod
    def _load_asset(
        cls, path: UPath, *, value_class: type[AnyPath] | None = None
    ) -> UPath:
        return path

    def freeze_asset(self, value: AnyPath, path: UPath) -> None:
        """Freeze the directory to the asset path.

        Copies the source directory to the destination as-is. This method supports
        both local and remote (e.g., S3) destinations via UPath.

        Args:
            value: The source directory to freeze (can be Path or UPath).
            path: The destination path where the frozen asset will be stored.

        Raises:
            FileNotFoundError: If the source directory does not exist.
            NotADirectoryError: If the source path is not a directory.
        """
        value = UPath(value)
        if not value.exists():
            raise FileNotFoundError(
                f"Source directory to freeze does not exist: {value}"
            )
        if not value.is_dir():
            raise NotADirectoryError(
                f"Source path to freeze is not a directory: {value}"
            )

        if path.exists():
            path.fs.rm(str(path), recursive=True)
        path.fs.copy(path_to_string(value), path_to_string(path), recursive=True)

    def assert_asset_equal(self, value: AnyPath, path: UPath) -> None:
        """Assert that the generated directory matches the frozen asset.

        Compares the generated directory against the frozen baseline, accounting for
        any expected differences.

        Args:
            value: The generated directory to compare (can be Path or UPath).
            path: The path to the frozen asset directory.

        Raises:
            AssertionError: If the directories differ in unexpected ways.
        """
        __tracebackhide__ = True
        value = UPath(value)

        left_only, right_only, diff_files = self._collect_differences(path, value)

        # Filter out expected missing files
        unexpected_missing = [
            f
            for f in left_only
            if not self._matches_pattern(str(f), self.expected_missing_files)
        ]

        # Filter out expected added files
        unexpected_added = [
            f
            for f in right_only
            if not self._matches_pattern(str(f), self.expected_added_files)
        ]

        errors: list[str] = []
        if unexpected_missing:
            errors.append(
                f"Missing files in generated: {[str(f) for f in unexpected_missing]}"
            )
        if unexpected_added:
            errors.append(
                f"Unexpected files in generated: {[str(f) for f in unexpected_added]}"
            )
        if diff_files:
            errors.append(
                f"Files with different content: {[str(f) for f in diff_files]}"
            )

        assert not errors, "Directory comparison failed:\n" + "\n".join(
            f"  - {e}" for e in errors
        )

    def _collect_differences(
        self, frozen_dir: UPath, generated_dir: UPath
    ) -> tuple[list[UPath], list[UPath], list[UPath]]:
        """Compare two directories and collect all differences.

        Returns:
            A tuple of three lists:
            - left_only: Files present only in the frozen directory.
            - right_only: Files present only in the generated directory.
            - diff_files: Files present in both but with different content.
        """
        frozen_files = self._list_all_files(frozen_dir)
        generated_files = self._list_all_files(generated_dir)

        left_only = sorted(frozen_files - generated_files)
        right_only = sorted(generated_files - frozen_files)

        # Check common files for content differences
        diff_files: list[UPath] = []
        for rel_path in sorted(frozen_files & generated_files):
            if not self._files_equal(frozen_dir, generated_dir, str(rel_path)):
                diff_files.append(rel_path)

        return left_only, right_only, diff_files

    def _files_equal(
        self, frozen_dir: UPath, generated_dir: UPath, rel_path: str
    ) -> bool:
        """Compare two files for equality.

        For text files, replacers are applied before comparison. Binary files are
        compared by byte-equivalence.
        """
        frozen_path = frozen_dir / rel_path
        generated_path = generated_dir / rel_path

        # Try text comparison first (allows replacers to be applied)
        try:
            frozen_content = frozen_path.read_text()
            generated_content = generated_path.read_text()
            return self._apply_replacers(
                rel_path, frozen_content
            ) == self._apply_replacers(rel_path, generated_content)
        except UnicodeDecodeError:
            # Fall back to binary comparison
            return frozen_path.read_bytes() == generated_path.read_bytes()

    def _apply_replacers(self, rel_path: str, content: str) -> str:
        """Apply all matching replacers to file content in definition order."""
        for pattern, replacer in self.replacers.items():
            if fnmatch(rel_path, pattern):
                content = replacer(content)
        return content

    def _matches_pattern(self, rel_path: str, patterns: set[str]) -> bool:
        """Check if a relative path matches any of the given glob patterns."""
        return any(fnmatch(rel_path, pattern) for pattern in patterns)

    def _list_all_files(self, directory: UPath) -> set[UPath]:
        """Recursively list all files in a directory as relative paths."""
        return {
            UPath(item.relative_to(directory))
            for item in directory.rglob("*")
            if item.is_file()
        }
