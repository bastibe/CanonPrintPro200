import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import pyvips as v

from canonprint.ui import Layout, Paper, W, Window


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
