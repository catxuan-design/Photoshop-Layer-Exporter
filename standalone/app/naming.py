from __future__ import annotations

import re

from .models import ExportOptions


_ILLEGAL = re.compile(r'[<>:"/\\|?*]')
_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_component(value: str, fallback: str) -> str:
    cleaned = _ILLEGAL.sub("_", str(value)).strip().rstrip(" .")
    if not cleaned:
        cleaned = _ILLEGAL.sub("_", fallback).strip().rstrip(" .") or "图层"
    if cleaned.upper() in _RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned


class LayerNamer:
    def __init__(self, options: ExportOptions, max_component_length: int = 240):
        self.options = options
        self.max_component_length = max(12, max_component_length)
        self._sequence = 0
        self._group_sequences: dict[str, int] = {}
        self._counts: dict[str, int] = {}

    def _formatted_sequence(self, offset: int) -> str:
        value = self.options.sequence_start + offset
        return str(value).zfill(self.options.sequence_digits)

    def next_name(
        self,
        layer_name: str,
        group_name: str | None = None,
        group_key: str | None = None,
    ) -> str:
        self._sequence += 1
        if self.options.naming_mode == "custom":
            stem = f"{self.options.base_name}_{self._formatted_sequence(self._sequence - 1)}"
        elif self.options.naming_mode == "group" and group_name:
            key = (group_key or group_name).casefold()
            offset = self._group_sequences.get(key, 0)
            self._group_sequences[key] = offset + 1
            stem = f"{group_name}_{self._formatted_sequence(offset)}"
        elif self.options.naming_mode == "affix":
            stem = f"{self.options.prefix}{layer_name}{self.options.suffix}"
        else:
            stem = layer_name

        stem = sanitize_component(stem, f"图层_{self._sequence}")
        key = stem.casefold()
        count = self._counts.get(key, 0) + 1
        self._counts[key] = count
        duplicate = "" if count == 1 else f"_{count}"
        room = self.max_component_length - len(".png") - len(duplicate)
        stem = stem[: max(1, room)].rstrip(" .") or f"图层_{self._sequence}"
        return f"{stem}{duplicate}.png"
