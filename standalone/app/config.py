from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from .models import ExportOptions


APP_DISPLAY_NAME = "PSD图层批量导出工具"
from product_release import APP_VERSION
APP_AUTHOR = "by catxuan"
APP_ID = "psd-layer-batch-exporter"


class SettingsStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> ExportOptions:
        if not self.path.exists():
            return ExportOptions()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            self._backup_corrupt_file()
            return ExportOptions()
        return ExportOptions.from_mapping(data)

    def save(self, options: ExportOptions) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(options.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, self.path)

    def _backup_corrupt_file(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup = self.path.with_name(f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}")
        try:
            os.replace(self.path, backup)
        except OSError:
            pass
