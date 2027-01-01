"""A view in sheet coordinates. The page edge is distinct from the ink limit."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QTransform
from PySide6.QtWidgets import QWidget

from .colour import transform
from .render import load, pixels16, resample


def thumbnail(path, proof=None):
    im, profile = load(path)
    embedded = profile is not None
    size = im.width, im.height
    scale = min(1, 1500 / max(size))
    small, profile = resample((im, profile), *(max(1, round(n * scale)) for n in size))
    rgb = pixels16(small)
    if proof:
        proof.validate()
        with transform(profile, proof.profile, proof.intent, proof.bpc) as apply:
            rgb = apply(rgb)
        profile = proof.profile
    with transform(profile, None) as apply:
        data = (apply(rgb) >> 8).astype("uint8").copy(order="C")
    h, w, _ = data.shape
    return (
        QImage(data.data, w, h, 3 * w, QImage.Format_RGB888).copy(),
        size,
        embedded,
    )


class Preview(QWidget):
    moved = Signal(tuple)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 300)
        self.image = self.geometry_data = self.drag = None
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, e):
        if self.geometry_data:
            self.drag = (e.position(), self.pan)
            self.setCursor(Qt.ClosedHandCursor)

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseMoveEvent(self, e):
        if not self.drag or not self.geometry_data:
            return
        start, pan = self.drag
        delta = e.position() - start
        g = self.geometry_data

        def move(i, d):
            travel = g.travel(i) * self.scale
            return max(-1, min(1, pan[i] + d / travel))

        self.moved.emit((move(0, delta.x()), move(1, delta.y())))

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor("#808080"))
            g = self.geometry_data
            if not self.image or not g:
                p.setPen(QColor("#101010"))
                p.drawText(
                    self.rect(),
                    Qt.AlignCenter,
                    "Drop a photograph here   ·   Ctrl+O"
                    if not self.image
                    else "Check layout settings",
                )
                return
            w, h = g.sheet
            self.scale = min((self.width() - 88) / w, (self.height() - 88) / h)
            p.translate(
                (self.width() - w * self.scale) / 2,
                (self.height() - h * self.scale) / 2,
            )
            p.scale(self.scale, self.scale)
            sheet = QRectF(0, 0, w, h)
            p.fillRect(
                sheet.translated(5 / self.scale, 6 / self.scale), QColor("#40000000")
            )
            p.fillRect(sheet, Qt.white)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.save()
            p.setClipRect(QRectF(*g.clip))
            p.drawImage(QRectF(*g.photo), self.image)
            p.restore()
            # Draw in screen coordinates so the guide stays legible at any scale.
            edge = p.transform().mapRect(sheet)
            limit = p.transform().mapRect(QRectF(*g.raster))
            p.resetTransform()
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            # Interleave two translucent strokes without a solid backing line.
            for colour, offset in (("#b0263038", 0), ("#b0ffffff", 6)):
                pen = QPen(QColor(colour), 0.75, Qt.DashLine, Qt.FlatCap)
                pen.setDashPattern([6, 6])
                pen.setDashOffset(offset)
                p.setPen(pen)
                p.drawRect(edge)
            p.restore()
            if not self.borderless:
                p.setPen(QPen(QColor("#697178"), 1, Qt.DotLine))
                p.drawRect(limit)
            p.setPen(QColor("#101010"))
            p.drawText(
                QRectF(0, self.height() - 42, self.width(), 42),
                Qt.AlignCenter | Qt.TextWordWrap,
                f"{w / 100:g} × {h / 100:g} mm    ·    "
                + (
                    "Dashed line is the paper edge"
                    if self.borderless
                    else "Dashed: paper edge   ·   Dotted: printable area"
                ),
            )

    def show_photo(self, im, g, layout):
        self.geometry_data = g
        self.pan = layout.pan
        self.borderless = layout.borderless
        if im is None:
            self.image = None
        elif (
            getattr(self, "key", None) != (im.cacheKey(), layout.turns)
            or self.image is None
        ):
            self.key = im.cacheKey(), layout.turns
            self.image = im.transformed(QTransform().rotate(90 * layout.turns))
        self.update()
