"""在后台线程执行读取和改名，让窗口保持响应。"""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QThread, Signal


class Task(QThread):
    progressed = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(object)

    def __init__(self, work: Callable[[Task], object], parent: QObject) -> None:
        super().__init__(parent)
        self._work = work
        self._last_report = 0.0

    def run(self) -> None:
        try:
            result = self._work(self)
        except Exception as error:
            self.failed.emit(error)
        else:
            self.succeeded.emit(result)

    def report(self, done: int, total: int = 0) -> None:
        now = time.monotonic()
        if now - self._last_report > 0.05:
            self._last_report = now
            self.progressed.emit(done, total)
