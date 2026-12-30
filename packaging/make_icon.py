"""绘制程序图标（两行名称，中间一个箭头），输出 PNG 和 ICO。"""

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPolygonF

ASSETS = Path(__file__).resolve().parent.parent / "src" / "rename_previewer" / "assets"


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 64, size / 64)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#1d5fb8"))
    painter.drawRoundedRect(QRectF(2, 2, 60, 60), 13, 13)
    painter.setBrush(QColor("#a9c6ee"))
    painter.drawRoundedRect(QRectF(13, 13, 26, 8), 3, 3)
    painter.setBrush(QColor("white"))
    painter.drawRoundedRect(QRectF(13, 43, 38, 8), 3, 3)
    painter.setPen(QPen(QColor("white"), 4))
    painter.drawLine(32, 26, 32, 33)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPolygon(QPolygonF([QPointF(25, 32), QPointF(39, 32), QPointF(32, 39.5)]))
    painter.end()
    return image


if __name__ == "__main__":
    app = QGuiApplication([])
    ASSETS.mkdir(exist_ok=True)
    for name in ("icon.png", "icon.ico"):
        if not draw(256).save(str(ASSETS / name)):
            raise SystemExit(f"无法写入 {name}")
