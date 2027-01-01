import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import pytest
import pyvips as v

from canonprint.ui import Layout, Paper, W, Window


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    settings = QSettings(str(tmp_path / "test.ini"), QSettings.IniFormat)
    monkeypatch.setattr("canonprint.ui.QSettings", lambda *args: settings)
    return settings


def test_controls(tmp_path, monkeypatch):
    app = W.QApplication.instance() or W.QApplication([])
    path = tmp_path / "photo.png"
    v.Image.black(90, 60, bands=3).copy(interpretation="srgb").write_to_file(str(path))
    window = Window(
        str(path), Paper(mode="Printer"), Layout(fit="Fill", borderless=True)
    )
    window.show()

    def finish():
        assert window.worker.wait(10000)
        app.processEvents()
        assert not window.busy and not window.worker.error

    finish()
    assert window.save.isEnabled()
    assert window.view.geometry_data.pixels == (2488, 3710)
    window.edges[0].setValue(8)
    assert window.layout_spec().margins == (8, 8, 8, 8)
    window.link.setChecked(False)
    window.edges[2].setValue(12)
    assert window.layout_spec().margins == (8, 8, 12, 8)
    window.rotate.click()
    assert not window.view.geometry_data.landscape
    window.sheet_size.setCurrentText("A5")
    assert not window.bleed.isChecked()
    window.sheet_size.setCurrentText("4x6")
    window.host.setText("127.0.0.1")
    assert window.print_button.isEnabled()
    monkeypatch.setattr(W.QMessageBox, "question", lambda *args: W.QMessageBox.Cancel)
    window.print_button.click()
    assert not window.busy
    out = tmp_path / "offline.job"
    monkeypatch.setattr(W.QFileDialog, "getSaveFileName", lambda *args: (str(out), ""))
    window.save.click()
    finish()
    assert out.read_bytes().endswith(b"</cmd>\0")
    window.close()


@pytest.mark.parametrize("suffix", ["JPG", "SVG"])
def test_drop_pan_and_status(tmp_path, monkeypatch, suffix):
    from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtTest import QTest

    from canonprint.ivec import Ink, Status
    from canonprint.model import MEDIA
    from canonprint.ui import printer, style_app

    app = W.QApplication.instance() or W.QApplication([])
    style_app(app)
    assert not app.windowIcon().pixmap(64).isNull()
    path = tmp_path / f"photo.{suffix}"
    if suffix == "SVG":
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 60"/>')
    else:
        v.Image.black(90, 60, bands=3).copy(interpretation="srgb").write_to_file(
            str(path)
        )
    window = Window(None, Paper(mode="Printer"), Layout(borderless=True))
    window.show()
    window.host.setText("127.0.0.1")
    app.processEvents()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    for event_type in (QDragEnterEvent, QDropEvent):
        event = event_type(
            QPointF(15, 15), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier
        )
        app.sendEvent(window, event)
        assert event.isAccepted()
    assert window.worker.wait(5000)
    app.processEvents()
    assert window.photo == str(path) and window.host.text() == "127.0.0.1"
    assert not window.host.acceptDrops() and not window.profile.acceptDrops()
    if suffix == "SVG":
        assert "Vector" in window.summary.text() and "ppi" not in window.summary.text()
    view = window.view
    view.repaint()
    center = view.rect().center()
    QTest.mousePress(view, Qt.LeftButton, pos=center)
    QTest.mouseMove(view, center + QPoint(28, 15))
    QTest.mouseRelease(view, Qt.LeftButton, pos=center + QPoint(28, 15))
    assert min(window.pan) > 0 and view.geometry_data.white_edges
    window.move_photo((0, 0))
    inks = [
        Ink(c, "", n, "")
        for c, n in zip(
            ["M", "PC", "Y", "BK", "GY", "PM", "LGY", "C"],
            [90, 80, 80, 90, 20, 80, 30, 90],
            strict=True,
        )
    ]
    tray = {
        "inputbin_p1": {
            "current_custom_papertype": MEDIA["Photo Paper Pro Luster"]["uuid"],
            "currentpapersize": "na_index-4x6_4x6in",
        }
    }
    monkeypatch.setattr(
        printer, "check", lambda host: Status("idle", "", "", inks, tray, [])
    )
    window.status()
    assert window.worker.wait(5000)
    app.processEvents()
    QTest.qWait(40)
    app.processEvents()
    assert "Photo Paper Pro Luster" in window.notice.text()
    assert "Photo Paper Pro Platinum" in window.notice.text()
    assert window.levels.isVisible()
    btn = window.print_button
    assert btn.isEnabled()
    assert btn.width() >= btn.fontMetrics().horizontalAdvance(btn.text()) + 26
    assert not window.levels.visibleRegion().isEmpty()
    window.close()


@pytest.mark.parametrize("borderless", [False, True])
@pytest.mark.parametrize("extension", ["None", "Standard"])
@pytest.mark.parametrize("background", ["black", "white"])
def test_a3_fit_paper_edge(borderless, background, extension):
    from PySide6.QtGui import QImage

    from canonprint.preview import Preview

    app = W.QApplication.instance() or W.QApplication([])
    view = Preview()
    view.resize(600, 700)
    image = QImage(297, 420, QImage.Format_RGB32)
    image.fill(background)
    layout = Layout(size="A3", borderless=borderless, fit="Fit", extension=extension)
    view.show_photo(image, layout.geometry(297, 420), layout)
    app.processEvents()
    result = view.grab().toImage()
    # Portrait paper is height-limited, with its top edge at y=44.
    dpr = result.devicePixelRatio()
    row = [
        result.pixelColor(x, round(44 * dpr)).lightness()
        for x in range(round(200 * dpr), round(400 * dpr))
    ]
    # Both tones remain distinguishable without opaque black/white extremes.
    assert 30 < max(row) - min(row) < 180


def test_restore_modified_preset_and_layout(isolated_settings):
    app = W.QApplication.instance() or W.QApplication([])
    first = Window(None)
    first.preset.setCurrentText("Photo Paper Pro Platinum")
    first.apply_preset()
    original = first.paper()
    first.mode.setCurrentText("Printer")
    first.bpc.setChecked(False)
    first.sheet_size.setCurrentText("A3")
    first.bleed.setChecked(True)
    first.ext.setCurrentText("None")
    first.link.setChecked(False)
    first.edges[2].setValue(3)
    first.host.setText("myprinter.local")
    paper, layout = first.paper(), first.layout_spec()
    first.rotate_photo()
    first.pan = (0.2, 0.4)
    first.close()
    app.processEvents()
    second = Window(None)
    assert second.paper() == paper
    assert second.layout_spec() == layout
    assert not second.link.isChecked()
    assert second.host.text() == "myprinter.local"
    second.apply_preset()
    assert second.paper() == original
    override = Window(None, Paper(), options={"size": "A4"})
    assert override.paper() == Paper()
    assert override.layout_spec().size == "A4"
    assert override.layout_spec().extension == "None"
    second.close()
    override.close()


def test_restore_invalid_settings(isolated_settings):
    app = W.QApplication.instance() or W.QApplication([])
    isolated_settings.setValue("lastSetup", "broken")
    window = Window(None)
    assert window.paper() == Paper()
    assert window.layout_spec() == Layout()
    window.close()
    app.processEvents()
