from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Set

from fastapi import HTTPException, status


ALLOWED_SOURCE_EXTENSIONS: Set[str] = {".c", ".h"}
ALLOWED_SVD_EXTENSIONS: Set[str] = {".svd", ".xml"}
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from user-supplied filenames."""
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename must not be empty.",
        )
    # Normalize both Windows and POSIX separators before taking basename
    base = filename.replace("\\", "/").split("/")[-1].strip()
    if not base or base in {".", ".."}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename.",
        )
    cleaned = SAFE_FILENAME_RE.sub("_", base).lstrip(".")
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid filename after sanitization.",
        )
    # Limit filename length while preserving extension
    if len(cleaned) > 120:
        stem, ext = os.path.splitext(cleaned)
        cleaned = f"{stem[:100]}{ext[:18]}"
    return cleaned


def validate_extension(filename: str, allowed_extensions: Set[str]) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in allowed_extensions:
        allowed = ", ".join(sorted(allowed_extensions))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext or '(none)'}'. Allowed: {allowed}.",
        )
    return ext


def validate_file_size(data: bytes, max_bytes: int, label: str) -> None:
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded {label} file is empty.",
        )
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uploaded {label} exceeds maximum size of {max_bytes // (1024 * 1024)} MiB.",
        )


def ensure_within_directory(base_dir: Path, target_path: Path) -> Path:
    """Prevent path traversal by verifying target_path resolves inside base_dir."""
    base_resolved = base_dir.resolve()
    target_resolved = target_path.resolve()
    try:
        target_resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Path traversal detected.",
        ) from exc
    return target_resolved
