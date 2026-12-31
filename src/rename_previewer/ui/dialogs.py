"""需要用户确认的对话框。只在有风险或需要预览时出现。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ..core.history import Record
from ..core.planner import Plan, Status
from ..i18n import Text, t, tr
from .table import UNDO_HEADERS, ItemTable
from .widgets import ProblemLabel, button, label


def ask(
    parent: QWidget | None,
    title: Text,
    text: Text | str,
    detail: Text | str,
    accept: Text,
    reject: Text,
) -> bool:
    """两个按钮的确认框；默认停在“不执行”上，误按回车不会开始操作。"""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(str(title))
    box.setText(f"<b>{text}</b>" if isinstance(text, Text) else str(text))
    box.setInformativeText(str(detail))
    yes = box.addButton(str(accept), QMessageBox.ButtonRole.AcceptRole)
    no = box.addButton(str(reject), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(no)
    box.setEscapeButton(no)
    box.exec()
    return box.clickedButton() is yes


def tell(parent: QWidget | None, title: Text, text: Text) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle(str(title))
    box.setText(str(text))
    box.addButton(tr("button.ok"), QMessageBox.ButtonRole.AcceptRole)
    box.exec()


def ask_text(parent: QWidget | None, title: Text, text: Text, accept: Text) -> str:
    """让用户输入一小段文字；取消时返回空串。"""
    box = QInputDialog(parent)
    box.setWindowTitle(str(title))
    box.setLabelText(str(text))
    box.setOkButtonText(str(accept))
    box.setCancelButtonText(tr("button.cancel"))
    return box.textValue().strip() if box.exec() else ""


def confirm_risks(parent: QWidget, plan: Plan, location_warning: Text | None) -> bool:
    """普通改名点按钮就执行（可以撤销）；只有容易出事的情况才再问一次。"""
    risks = []
    changed = sum(item.extension_changed for item in plan.ready)
    if changed:
        risks.append(t("confirm.extension", n=changed))
    if location_warning:
        risks.append(location_warning)
    if not risks:
        return True
    count = len(plan.ready)
    return ask(
        parent,
        t("confirm.title"),
        t("confirm.text", n=count),
        "\n\n".join(map(str, risks)),
        t("action.rename", n=count),
        t("button.cancel"),
    )


class UndoDialog(QDialog):
    """撤销前的预览：列出每个文件会恢复成什么名称。"""

    def __init__(self, parent: QWidget, record: Record, plan: Plan) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("undo.title"))
        self.resize(820, 480)
        ready, blocked = len(plan.ready), plan.count(Status.BLOCKED)
        heading = label(style="title")
        heading.setText(tr("undo.heading", n=ready))
        when = label(style="muted")
        when.setText(tr("undo.when", time=f"{record.created:%Y-%m-%d %H:%M}"))
        self.problems = ProblemLabel()
        self.problems.set_text(tr("undo.blocked", n=blocked) if blocked else "")

        card = QFrame()
        card.setObjectName("card")
        self.table = ItemTable()
        self.table.detail = label(wrap=True)
        self.table.detail.setContentsMargins(8, 4, 8, 0)
        self.table.show_items(plan.items, headers=UNDO_HEADERS)
        self.table.show_folders(len({item.folder for item in plan.items}) > 1)
        inner = QVBoxLayout(card)
        inner.setContentsMargins(10, 6, 10, 10)
        inner.addWidget(self.table, 1)
        inner.addWidget(self.table.detail)

        self.accept_button = button("undo.title", self.accept, "primary")
        self.accept_button.setText(tr("undo.accept", n=ready))
        self.accept_button.setEnabled(ready > 0)
        self.accept_button.setAutoDefault(False)
        cancel = button("button.cancel", self.reject)
        cancel.setDefault(True)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.accept_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        layout.addWidget(heading)
        layout.addWidget(when)
        layout.addWidget(self.problems)
        layout.addWidget(card, 1)
        layout.addLayout(buttons)
