"""Compact status and ink display with text equivalents."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

COLOURS = {
    "M": "#c92b80",
    "PC": "#63cdeb",
    "Y": "#f2cd28",
    "BK": "#25282a",
    "GY": "#84888c",
    "PM": "#ed97bd",
    "LGY": "#babec1",
    "C": "#008db9",
}


class InkLevels(QWidget):
    def __init__(self):
        super().__init__()
        self.set_status(None)

    def set_status(self, st):
        self.st = st
        self.setVisible(st is not None)
        if st:
            self.setFixedHeight(self.fontMetrics().height() * 3 + 48)
            description = ", ".join(
                f"{i.color} {i.level}%" if i.level >= 0 else f"{i.color} unknown"
                for i in st.inks
            )
            self.setAccessibleName(st.status + " " + description)
            self.setToolTip(description)
            self.update()

    def paintEvent(self, event):
        st = self.st
        if not st:
            return
        h = self.fontMetrics().height()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#25aa78" if st.status == "idle" else "#df982d"))
            p.drawEllipse(QRectF(1, h / 2 - 5, 10, 10))
            ink = self.palette().windowText().color()
            p.setPen(ink)
            p.drawText(
                QRectF(17, 0, self.width() - 17, h),
                Qt.AlignVCenter,
                st.status.capitalize(),
            )
            width = self.width() / max(1, len(st.inks))
            font = p.font()
            font.setPointSizeF(max(7, font.pointSizeF() * 0.84))
            p.setFont(font)
            for k, item in enumerate(st.inks):
                x = k * width
                box = QRectF(x + width / 2 - 9, 2 * h + 6, 18, 34)
                p.setPen(self.palette().mid().color())
                p.setBrush(self.palette().base())
                p.drawRoundedRect(box, 3, 3)
                level = max(0, min(item.level, 100))
                fill = box.adjusted(2, 2, -2, -2)
                fill.setTop(fill.bottom() - fill.height() * level / 100)
                p.fillRect(fill, QColor(COLOURS.get(item.color, "#778899")))
                p.setPen(ink)
                p.drawText(QRectF(x, h + 3, width, h), Qt.AlignCenter, item.color)
                p.drawText(
                    QRectF(x, 2 * h + 43, width, h),
                    Qt.AlignCenter,
                    f"{level}%" if item.level >= 0 else "—",
                )
