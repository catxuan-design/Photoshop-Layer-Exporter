from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal


SizeMode = Literal["canvas", "trim"]
NamingMode = Literal["layer", "affix", "custom", "group"]


@dataclass(frozen=True)
class ExportOptions:
    include_hidden: bool = False
    export_groups: bool = False
    size_mode: SizeMode = "canvas"
    naming_mode: NamingMode = "layer"
    prefix: str = ""
    suffix: str = ""
    base_name: str = "图层"
    sequence_digits: int = 1
    sequence_start: int = 1

    @classmethod
    def from_mapping(cls, data: Any) -> "ExportOptions":
        if not isinstance(data, dict):
            return cls()
        defaults = cls()
        return cls(
            include_hidden=data.get("include_hidden")
            if isinstance(data.get("include_hidden"), bool)
            else defaults.include_hidden,
            export_groups=data.get("export_groups")
            if isinstance(data.get("export_groups"), bool)
            else defaults.export_groups,
            size_mode=data.get("size_mode")
            if data.get("size_mode") in ("canvas", "trim")
            else defaults.size_mode,
            naming_mode=data.get("naming_mode")
            if data.get("naming_mode") in ("layer", "affix", "custom", "group")
            else defaults.naming_mode,
            prefix=data.get("prefix") if isinstance(data.get("prefix"), str) else defaults.prefix,
            suffix=data.get("suffix") if isinstance(data.get("suffix"), str) else defaults.suffix,
            base_name=(data.get("base_name") or "").strip()
            if isinstance(data.get("base_name"), str) and data.get("base_name", "").strip()
            else defaults.base_name,
            sequence_digits=data.get("sequence_digits")
            if isinstance(data.get("sequence_digits"), int)
            and not isinstance(data.get("sequence_digits"), bool)
            and 1 <= data["sequence_digits"] <= 6
            else defaults.sequence_digits,
            sequence_start=data.get("sequence_start")
            if isinstance(data.get("sequence_start"), int)
            and not isinstance(data.get("sequence_start"), bool)
            and 0 <= data["sequence_start"] <= 999999999
            else defaults.sequence_start,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ExportItem:
    layer_path: str
    output_path: Path | None
    kind: str
    status: str
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["output_path"] = str(self.output_path) if self.output_path else None
        return result


@dataclass
class ExportResult:
    source: Path
    output_directory: Path | None = None
    status: str = "waiting"
    items: list[ExportItem] = field(default_factory=list)
    error: str = ""

    @property
    def exported(self) -> int:
        return sum(item.status == "success" for item in self.items)

    @property
    def skipped(self) -> int:
        return sum(item.status == "skipped" for item in self.items)

    @property
    def failed(self) -> int:
        return sum(item.status == "failed" for item in self.items)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": str(self.source),
            "output_directory": str(self.output_directory) if self.output_directory else None,
            "status": self.status,
            "items": [item.to_dict() for item in self.items],
            "exported": self.exported,
            "skipped": self.skipped,
            "failed": self.failed,
            "error": self.error,
        }
