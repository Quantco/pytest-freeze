# Copyright QuantCo
# SPDX-License-Identifier: BSD-3-Clause

from __future__ import annotations

import os

from upath import UPath


def join_asset_name(freeze_path: UPath, asset_name: str | None) -> UPath:
    """Join an asset name onto a freeze path.

    Args:
        freeze_path: The freeze directory the asset lives in.
        asset_name: The asset's path component within the freeze path, or ``None`` if
            the asset *is* the freeze path itself (i.e. a whole-directory asset). Must
            be a single path component containing no path separators (``/`` or ``\\``)
            and no traversal segments (``.`` or ``..``).

    Returns:
        The path to the asset, or ``freeze_path`` unchanged if ``asset_name`` is
        ``None``.

    Raises:
        ValueError: If ``asset_name`` is empty or contains path logic (a separator or
            a ``.``/``..`` traversal segment) rather than being a plain path component.
    """
    if asset_name is None:
        return freeze_path
    if (
        asset_name == ""
        or "/" in asset_name
        or "\\" in asset_name
        or asset_name in (".", "..")
    ):
        raise ValueError(
            f"Asset name must be a single path component without path separators or "
            f"traversal segments, got '{asset_name}'."
        )
    return freeze_path / asset_name


def path_to_string(path: UPath) -> str:
    """Convert a UPath to a string, ensuring that directory paths end with a trailing
    slash.

    This is required for consistent behavior with fsspec.copy - without the trailing
    slash, the behavior depends on whether the target directory exists:
    - For a target directory that exists, the entire source directory is copied into
      the target, leading to an extra directory level above the contents with the name
      of the source directory.
    - For a target directory that does not exist, only the contents of the source
      directory are copied into the target.

    See the examples in:
    https://filesystem-spec.readthedocs.io/en/latest/copying.html#single-source-to-single-target

    To get consistent results, we therefore ensure that directory paths always end
    with a trailing slash. That way, only the contents of the source directory are
    copied in both cases.
    """
    str_path = str(path)
    # Use os.path.sep for local paths, but "/" for remote paths (S3, etc.)
    sep = os.path.sep if path.protocol == "file" else "/"
    if path.is_dir() and str_path[-1] != sep:
        return str_path + sep
    return str_path
