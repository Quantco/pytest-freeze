# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

from pathlib import Path

from upath import UPath


class Dircmp:
    """Recursive directory comparison.

    Walks two directory trees in parallel and partitions every encountered file into
    one of four buckets: only present on the left, only present on the right,
    byte-identical between the two sides, or differing. Subdirectories that exist on
    only one side are expanded so that all descendant files appear in
    `left_only` or `right_only`.

    Works with any `upath.UPath`-supported filesystem, including S3.
    """

    def __init__(self, lhs: UPath | Path, rhs: UPath | Path) -> None:
        """
        Args:
            lhs: Root of the left directory tree.
            rhs: Root of the right directory tree.
        """
        self.left_only: list[UPath] = []
        self.right_only: list[UPath] = []
        self.same_files: list[tuple[UPath, UPath]] = []
        self.diff_files: list[tuple[UPath, UPath]] = []

        self._compare_dirs(UPath(lhs), UPath(rhs))

    def _compare_dirs(self, lhs_dir: UPath, rhs_dir: UPath) -> None:
        lhs_entries = (
            {p.name: p for p in lhs_dir.iterdir()}
            if lhs_dir.exists() and lhs_dir.is_dir()
            else {}
        )
        rhs_entries = (
            {p.name: p for p in rhs_dir.iterdir()}
            if rhs_dir.exists() and rhs_dir.is_dir()
            else {}
        )

        for name in sorted(lhs_entries.keys() - rhs_entries.keys()):
            self.left_only.extend(_walk_files(lhs_entries[name]))

        for name in sorted(rhs_entries.keys() - lhs_entries.keys()):
            self.right_only.extend(_walk_files(rhs_entries[name]))

        for name in sorted(lhs_entries.keys() & rhs_entries.keys()):
            lhs_path, rhs_path = lhs_entries[name], rhs_entries[name]
            if lhs_path.is_dir() and rhs_path.is_dir():
                self._compare_dirs(lhs_path, rhs_path)
            elif lhs_path.is_file() and rhs_path.is_file():
                if _files_equal(lhs_path, rhs_path):
                    self.same_files.append((lhs_path, rhs_path))
                else:
                    self.diff_files.append((lhs_path, rhs_path))
            else:
                # Type mismatch (file vs directory): treat as removed/added.
                self.left_only.extend(_walk_files(lhs_path))
                self.right_only.extend(_walk_files(rhs_path))


def find_diffs_in_test_local_asset_pairs(
    base: Path, head: Path, scan_root: Path, subdir: str
) -> list[tuple[UPath, UPath]]:
    """Enumerate diff-file pairs for repos using ``TestLocalAssetStorage``.

    Walks ``<base>/<scan_root>`` and ``<head>/<scan_root>`` for directories named
    ``subdir`` (e.g. ``_expectation``), pairs them by repo-relative path, and runs
    `Dircmp` on each pair to collect differing files. Subdirs present on
    only one side are skipped.
    """
    base_root = base / scan_root
    head_root = head / scan_root

    def _find_subdirs(root: Path) -> set[Path]:
        if not root.exists():
            return set()
        return {p.relative_to(root) for p in root.rglob(subdir) if p.is_dir()}

    common = _find_subdirs(base_root) & _find_subdirs(head_root)

    diff_files: list[tuple[UPath, UPath]] = []
    for rel in sorted(common):
        cmp = Dircmp(base_root / rel, head_root / rel)
        diff_files.extend(cmp.diff_files)
    return diff_files


def _walk_files(path: UPath) -> list[UPath]:
    """Return ``path`` if it's a file, or all descendant files if it's a directory."""
    if path.is_dir():
        return [p for p in path.rglob("*") if p.is_file()]
    return [path]


def _files_equal(lhs: UPath, rhs: UPath) -> bool:
    """Compare two files for byte-equality.

    Skips reading contents when sizes differ. Reads bytes for the actual comparison.
    """
    if lhs.stat().st_size != rhs.stat().st_size:
        return False
    return lhs.read_bytes() == rhs.read_bytes()
