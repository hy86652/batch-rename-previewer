"""程序入口。"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QLocale, QLockFile, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import i18n
from .core.history import HistoryStore
from .i18n import t
from .settings import Settings
from .ui import theme
from .ui.dialogs import tell
from .ui.main_window import MainWindow


def create_app(argv: list[str]) -> QApplication:
    app = QApplication(argv)
    app.setApplicationName("Batch Rename Previewer")
    app.setWindowIcon(QIcon(str(theme.ICON_PATH)))
    theme.install(app)
    return app


def system_language() -> str:
    return "zh" if QLocale.system().uiLanguages()[0].startswith("zh") else "en"


def main() -> int:
    app = create_app(sys.argv)
    store = HistoryStore()
    settings = Settings(store.folder.parent / "settings.json", system_language())
    i18n.set_language(settings.language)
    if "--smoke-test" in sys.argv:
        # 供打包后自检：能创建并绘制主窗口就算通过，不读写任何用户文件
        window = MainWindow(store, settings)
        window.show()
        QTimer.singleShot(500, app.quit)
        return app.exec()

    # 同时开两个窗口会互相把对方未完成的操作误认为“意外中断”
    lock = QLockFile(str(store.folder.parent / "running.lock"))
    lock.setStaleLockTime(0)  # 只凭进程是否还在判断，不按时间过期
    try:
        store.folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass  # 改名前保存撤销记录时会再次检查，并给出说明
    else:
        if not lock.tryLock(100) and lock.error() == QLockFile.LockError.LockFailedError:
            tell(None, t("running.title"), t("running.text"))
            return 0

    window = MainWindow(store, settings)
    window.show()
    window.check_unfinished()
    # 把文件拖到程序图标上打开时，路径会作为参数传入
    if paths := [path for path in sys.argv[1:] if os.path.exists(path)]:
        window.load(paths)
    return app.exec()
