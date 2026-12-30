"""少量界面偏好：语言和模式。读写失败时用默认值，不影响改名。"""

from __future__ import annotations

import json
from pathlib import Path

from .i18n import LANGUAGES

MODES = ("simple", "advanced")


class Settings:
    def __init__(self, path: Path, default_language: str = "zh") -> None:
        self._path = path
        self.language = default_language
        self.mode = MODES[0]
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
            if stored.get("language") in LANGUAGES:
                self.language = stored["language"]
            if stored.get("mode") in MODES:
                self.mode = stored["mode"]
        except (OSError, ValueError, AttributeError):
            pass

    def save(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(
                json.dumps({"language": self.language, "mode": self.mode}), encoding="utf-8"
            )
        except OSError:
            pass
