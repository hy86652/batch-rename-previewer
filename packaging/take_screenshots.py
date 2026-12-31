"""用示例文件运行真实程序，走一遍流程并保存窗口画面到 docs/。

示例文件放在“公用图片”下新建的文件夹里（已存在则停止），结束后删除。
设置和撤销记录写到临时位置，不影响你自己的数据。
"""

import os
import shutil
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import Qt

DOCS = Path(__file__).resolve().parent.parent / "docs"
PICTURES = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Pictures"
CHINESE = (
    PICTURES / "旅行照片",
    ("IMG 2041.JPG", "IMG 2042.JPG", "IMG 2043.JPG", "海边 日落.png", "海边-日落.png",
     "行程 安排.docx", "旅行清单.xlsx"),
)  # fmt: skip
ENGLISH = (
    PICTURES / "Trip photos",
    ("IMG 2041.JPG", "IMG 2042.JPG", "IMG 2043.JPG", "Beach sunset.png", "Beach-sunset.png",
     "Packing list.xlsx", "Travel plan.docx"),
)  # fmt: skip


def main() -> None:
    data = tempfile.mkdtemp()
    os.environ["RENAME_PREVIEWER_DATA_DIR"] = data

    from rename_previewer.app import create_app
    from rename_previewer.core.history import HistoryStore
    from rename_previewer.core.planner import Status
    from rename_previewer.core.rules import AddDate, ReplaceText
    from rename_previewer.ui.main_window import MainWindow

    app = create_app(["screenshots"])
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    created = []
    try:
        for folder, names in (CHINESE, ENGLISH):
            folder.mkdir()  # 已存在时报错，避免碰到别人的文件
            created.append(folder)
            for name in names:
                (folder / name).write_text("示例", encoding="utf-8")
                os.utime(folder / name, (1_772_700_000, 1_772_700_000))
        window = MainWindow(HistoryStore())
        window.resize(1040, 640)
        window.show()

        def settle() -> None:
            end = time.monotonic() + 0.4
            while time.monotonic() < end or window._scanning or window._renaming:
                app.processEvents()
                time.sleep(0.01)

        def shoot(name: str) -> None:
            settle()
            if not window.grab().save(str(DOCS / f"{name}.png")):
                raise SystemExit(f"无法写入 {name}")

        shoot("zh-start")
        window.load([str(CHINESE[0])])
        settle()
        window.simple.inputs["name"]["name"].setText("旅行")
        settle()
        window.table.edit_name(2)
        shoot("zh-edit")
        window.table.setFocus()
        settle()
        shoot("zh-simple")

        def combine_rules() -> None:
            window.mode.set_value("advanced")
            window.rules.clear()
            window.rules.add_rules([ReplaceText(find=" ", replacement="-"), AddDate()])
            settle()
            window.table.selectRow(first_problem())

        def first_problem() -> int:
            return next(
                i for i, item in enumerate(window.plan.items) if item.status == Status.BLOCKED
            )

        combine_rules()
        shoot("zh-advanced")
        window.mode.set_value("simple")
        settle()
        window.run_button.click()
        shoot("zh-result")

        window.set_language("en")
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
        window.load([str(ENGLISH[0])])
        settle()
        window.simple.reset()
        window.simple.inputs["name"]["name"].setText("Trip")
        shoot("en-simple-dark")
        window.table.edit_name(2)
        shoot("en-edit-dark")
        window.table.setFocus()
        settle()
        combine_rules()
        shoot("en-advanced-dark")
        window.close()
    finally:
        for folder in created:
            shutil.rmtree(folder)
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()
