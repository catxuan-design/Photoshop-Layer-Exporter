from __future__ import annotations

import os
from pathlib import Path
from typing import Sequence


_DOCUMENT_SUFFIXES = {".psd", ".psb"}


def _identity(path: Path) -> str:
    return os.path.normcase(str(path.resolve(strict=False)))


def discover_documents(paths: Sequence[str]) -> list[Path]:
    found: list[Path] = []
    seen: set[str] = set()

    def add(candidate: Path) -> None:
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError):
            return
        if not resolved.is_file() or resolved.suffix.lower() not in _DOCUMENT_SUFFIXES:
            return
        key = _identity(resolved)
        if key not in seen:
            seen.add(key)
            found.append(resolved)

    for raw_path in paths:
        candidate = Path(raw_path)
        if candidate.is_file():
            add(candidate)
            continue
        if not candidate.is_dir():
            continue
        for root, directories, filenames in os.walk(candidate, followlinks=False):
            directories.sort(key=str.casefold)
            for filename in sorted(filenames, key=str.casefold):
                add(Path(root) / filename)
    return found


def reserve_output_directory(source: Path) -> Path:
    source = Path(source)
    base = source.parent / source.stem
    index = 1
    while True:
        candidate = base if index == 1 else source.parent / f"{source.stem}_{index}"
        try:
            candidate.mkdir()
            return candidate
        except FileExistsError:
            index += 1
