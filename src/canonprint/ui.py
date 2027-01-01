import json
from dataclasses import asdict, replace
from pathlib import Path
from threading import Event

from PySide6 import QtWidgets as W
from PySide6.QtCore import QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon

from . import job, printer
from .indicators import InkLevels
from .model import (
    EXTENSIONS,
    FEEDS,
    INTENTS,
    MEDIA,
    SIZES,
    Layout,
    Paper,
    papers,
    validate_job,
)
from .preview import Preview, thumbnail


class Worker(QThread):
    progress = Signal(int)

    def __init__(self, task):
        super().__init__()
        self.task = task
        self.cancel = Event()
        self.error = ""

    def run(self):
        def progress(n):
            if self.cancel.is_set():
                raise InterruptedError("Cancelled before sending")
            self.progress.emit(n)

        try:
            self.value = self.task(progress)
        except Exception as e:  # noqa: BLE001
            self.error = str(e) or type(e).__name__


def button(text, action):
    b = W.QPushButton(text)
    b.clicked.connect(action)
    return b


class Choice(W.QComboBox):
    def wheelEvent(self, event):
        event.ignore()


class Measurement(W.QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


def combo(items, current=None):
    b = Choice()
    b.addItems(list(items))
    if current:
        b.setCurrentText(current)
    b.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    return b


def line(*widgets):
    row = W.QHBoxLayout()
    for w in widgets:
        if w is None:
            row.addStretch()
        else:
            row.addWidget(w)
    return row


def number(value, lo=0, hi=1000, suffix=" mm"):
    n = Measurement()
    n.setRange(lo, hi)
    n.setSuffix(suffix)
    n.setDecimals(1)
    n.setValue(value)
    n.setKeyboardTracking(False)
    return n


def label(text=""):
    l = W.QLabel(text)
    l.setWordWrap(True)
    l.setTextFormat(Qt.PlainText)
    return l


def last_setup(settings):
    try:
        data = json.loads(settings.value("lastSetup", "{}"))
        preset = Paper(**data["preset"])
        paper = Paper(**data["paper"])
        layout = Layout(**data["layout"])
        for p in (preset, paper):
            media = MEDIA[p.media]
            if p.feed not in media["feeds"] or p.quality not in media["quality"]:
                raise ValueError
        if layout.size not in SIZES or layout.extension not in EXTENSIONS:
            raise ValueError
        layout = replace(layout, margins=tuple(layout.margins))
        if len(layout.margins) != 4:
            raise ValueError
        return preset, paper, layout, data["linked"]
    except (KeyError, TypeError, ValueError):
        return Paper(), Paper(), Layout(), True


class Window(W.QMainWindow):
    def __init__(self, path, paper=None, l=None, *, options=None):
        super().__init__()
        self.setWindowTitle("CanonPrint   /   PRO-200")
        self.resize(1200, 850)
        self.settings = QSettings("CanonPrint", "PRO-200")
        preset, current, previous, linked = last_setup(self.settings)
        if paper is not None:
            preset = current = paper
        if l is not None or (options and "margins" in options):
            linked = True
        l = replace(l or previous, **(options or {}))
        self.busy = False
        self.photo = self.im = None
        self.pan = l.pan
        self.turns = l.turns
        self.root = W.QWidget()
        self.setCentralWidget(self.root)
        outer = W.QVBoxLayout(self.root)
        self.open_button = button("Open photo…", self.choose)
        self.open_button.setShortcut("Ctrl+O")
        self.filename = label("One photo per sheet")
        self.filename.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Preferred)
        self.proof = W.QCheckBox("Soft proof · sRGB display")
        self.rotate = button("Rotate 90°", self.rotate_photo)
        outer.addLayout(line(self.open_button, self.filename, self.proof, self.rotate))
        body = W.QHBoxLayout()
        outer.addLayout(body, 1)
        self.view = Preview()
        self.view.moved.connect(self.move_photo)
        self.setAcceptDrops(True)
        body.addWidget(self.view, 1)
        self.side = side = W.QScrollArea()
        side.setWidgetResizable(True)
        side.setFrameShape(W.QFrame.NoFrame)
        side.setFixedWidth(376)
        body.addWidget(side)
        self.controls = W.QWidget()
        side.setWidget(self.controls)
        stack = W.QVBoxLayout(self.controls)

        def section(title):
            box = W.QGroupBox(title)
            stack.addWidget(box)
            form = W.QFormLayout(box)
            form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
            return form

        f = section("Paper preset")
        self.recipes = list(papers())
        self.saved_paths = self.settings.value("presets", [], type=list)
        for saved in self.saved_paths:
            try:
                recipe = Paper.load(saved)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                continue
            if recipe not in self.recipes:
                self.recipes.append(recipe)
        if preset not in self.recipes:
            self.recipes.append(preset)
        self.preset = combo([p.name for p in self.recipes])
        self.preset.setCurrentIndex(self.recipes.index(preset))
        f.addRow(self.preset)
        f.addRow(
            line(
                button("Load TOML…", self.import_paper),
                button("Save as…", self.save_paper),
            )
        )
        self.media = combo(MEDIA)
        self.feed = combo([])
        self.quality = combo([])
        f.addRow("Base media", self.media)
        f.addRow("Feed", self.feed)
        f.addRow("Quality", self.quality)
        f = section("Sheet")
        self.sheet_size = combo(SIZES, l.size)
        self.orientation = combo(["Auto", "Portrait", "Landscape"], l.orientation)
        self.bleed = W.QCheckBox("Borderless")
        self.bleed.setChecked(l.borderless)
        self.ext = combo(EXTENSIONS, l.extension)
        f.addRow("Size", self.sheet_size)
        f.addRow("Orientation", self.orientation)
        f.addRow(self.bleed, self.ext)
        f = section("Placement")
        self.fit = combo(["Fit", "Fill", "Width"], l.fit)
        self.zoom = number(l.zoom * 100, 100, 500, " %")
        self.width_mm = number(l.width, 1)
        f.addRow(
            "Scale", line(self.fit, button("Centre", lambda: self.move_photo((0, 0))))
        )
        self.zoom.setSingleStep(5)
        f.addRow("Zoom", self.zoom)
        f.addRow("Photo width", self.width_mm)
        self.link = W.QCheckBox("Link margins")
        self.link.setChecked(linked)
        self.edges = [number(v, 0, 600) for v in l.margins]
        f.addRow(self.link)
        f.addRow("Top / bottom", line(self.edges[0], self.edges[2]))
        f.addRow("Left / right", line(self.edges[1], self.edges[3]))
        f = section("Colour")
        self.mode = combo(["ICC", "Printer", "Unmanaged"])
        self.profile = W.QLineEdit()
        self.browse = button("…", self.pick_profile)
        self.intent = combo(INTENTS)
        self.bpc = W.QCheckBox("Black point compensation")
        f.addRow("Managed by", self.mode)
        f.addRow("Profile", line(self.profile, self.browse))
        f.addRow("Intent", self.intent)
        f.addRow(self.bpc)
        f = section("PRO-200")
        self.host = W.QLineEdit(self.settings.value("host", ""))
        self.host.setPlaceholderText("Printer hostname or IPv4")
        f.addRow(self.host)
        f.addRow(
            line(button("Discover", self.discover), button("Check status", self.status))
        )
        self.levels = InkLevels()
        self.report = None
        f.addRow(self.levels)
        self.info = label()
        f.addRow(self.info)
        stack.addStretch()
        self.summary = label()
        self.summary.setMinimumHeight(22)
        self.notice = label("Offline • No printer connection")
        self.notice.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Preferred)
        self.progress = W.QProgressBar()
        self.progress.setMaximumWidth(200)
        self.progress.hide()
        self.cancel = button("Cancel", self.stop)
        self.cancel.hide()
        self.save = button("Save job…", self.export)
        self.print_button = button("Print…", self.confirm)
        self.print_button.setObjectName("primary")
        outer.addWidget(self.summary)
        outer.addLayout(
            line(
                self.notice,
                self.progress,
                self.cancel,
                self.save,
                self.print_button,
            )
        )
        self.media.currentIndexChanged.connect(self.update_media)
        self.preset.activated.connect(self.apply_preset)
        # Let the main window handle file drops even over editable controls.
        for edit in self.findChildren(W.QLineEdit):
            edit.setAcceptDrops(False)
        self.set_paper(current)
        for w in (
            self.sheet_size,
            self.fit,
            self.orientation,
            self.ext,
            self.feed,
            self.quality,
        ):
            w.currentIndexChanged.connect(self.refresh)
        for w in (self.mode, self.intent):
            w.currentIndexChanged.connect(self.colour_changed)
        for w in (self.bpc, self.proof):
            w.toggled.connect(self.colour_changed)
        self.profile.editingFinished.connect(self.colour_changed)
        self.profile.textChanged.connect(self.refresh)
        self.host.textChanged.connect(self.refresh)
        self.host.textChanged.connect(self.info.clear)
        self.host.textChanged.connect(self.clear_status)
        self.bleed.toggled.connect(self.refresh)
        for n in (self.zoom, self.width_mm):
            n.valueChanged.connect(self.refresh)
        for n in self.edges:
            n.valueChanged.connect(self.margin)
        self.link.toggled.connect(lambda: self.margin(self.edges[0].value()))
        self.refresh()
        if path:
            self.open_photo(path)

    def update_media(self):
        m = MEDIA[self.media.currentText()]
        self.feed.clear()
        for feed in m["feeds"]:
            self.feed.addItem(FEEDS[feed], feed)
        self.feed.setCurrentIndex(max(0, self.feed.findData("AUTO")))
        self.quality.clear()
        for k in m["quality"]:
            self.quality.addItem({"1": "Highest", "2": "High"}[k], k)
        self.quality.setCurrentIndex(self.quality.findData("2"))

    def apply_preset(self):
        self.set_paper(self.recipes[self.preset.currentIndex()])

    def set_paper(self, p):
        self.proof.setChecked(False)
        self.media.setCurrentText(p.media)
        self.update_media()
        self.feed.setCurrentIndex(self.feed.findData(p.feed))
        self.quality.setCurrentIndex(self.quality.findData(p.quality))
        self.profile.setText(p.profile)
        self.intent.setCurrentText(p.intent)
        self.mode.setCurrentText(p.mode)
        self.bpc.setChecked(p.bpc)
        self.refresh()

    def paper(self):
        return Paper(
            self.preset.currentText(),
            self.media.currentText(),
            self.profile.text(),
            self.quality.currentData(),
            self.feed.currentData(),
            self.intent.currentText(),
            self.bpc.isChecked(),
            self.mode.currentText(),
        )

    def layout_spec(self):
        return Layout(
            self.sheet_size.currentText(),
            self.bleed.isChecked(),
            self.ext.currentText(),
            self.orientation.currentText(),
            self.fit.currentText(),
            tuple(n.value() for n in self.edges),
            self.width_mm.value(),
            self.zoom.value() / 100,
            self.pan,
            self.turns,
        )

    def margin(self, value):
        if self.link.isChecked():
            for n in self.edges:
                n.blockSignals(True)
                n.setValue(value)
                n.blockSignals(False)
        self.refresh()

    def rotate_photo(self):
        self.turns = (self.turns + 1) % 4
        self.move_photo((0, 0))

    def move_photo(self, pan):
        if not self.busy:
            self.pan = pan
            self.refresh()

    def refresh(self):
        self.bleed.setEnabled(SIZES[self.sheet_size.currentText()]["bleed"])
        if not SIZES[self.sheet_size.currentText()]["bleed"]:
            self.bleed.setChecked(False)
        self.ext.setEnabled(self.bleed.isChecked())
        self.zoom.setEnabled(self.fit.currentText() == "Fill")
        self.width_mm.setEnabled(self.fit.currentText() == "Width")
        p, l = self.paper(), self.layout_spec()
        for w in (self.browse, self.profile, self.intent, self.bpc):
            w.setEnabled(p.mode == "ICC")
        self.profile.setToolTip(p.profile)
        modified = p != self.recipes[self.preset.currentIndex()]
        self.preset.setToolTip(
            "Preset modified • Save as a new paper to reuse these settings"
            if modified
            else p.name
        )
        self.proof.setEnabled(p.mode == "ICC" and not self.busy and bool(self.photo))
        self.save.setEnabled(False)
        self.print_button.setEnabled(False)
        if not self.photo:
            return
        try:
            g = l.geometry(*self.dims)
            self.view.show_photo(self.im, g, l)
            validate_job(p, l)
            vector = Path(self.photo).suffix.lower() == ".svg"
            resolution = "Vector" if vector else f"{g.ppi:.0f} ppi"
            text = f"{g.photo[2] / 100:.1f} × {g.photo[3] / 100:.1f} mm photo   ·   {resolution}   ·   600 dpi / RGB12   ·   {p.mode}"
            if modified:
                text += "   ·   Modified preset"
            if self.proof.isChecked() and self.proof_recipe != p:
                text += "   ·   Refresh soft proof"
            if not vector and g.ppi < 200:
                text += "   ·   Low source resolution"
            if g.photo[2] > g.clip[2] + 1 or g.photo[3] > g.clip[3] + 1:
                text += "   ·   Cropped"
            if l.borderless and g.white_edges:
                text += "   ·   White edges on sheet"
            self.summary.setText(text)
            self.save.setEnabled(not self.busy)
            self.print_button.setEnabled(
                not self.busy and bool(self.host.text().strip())
            )
        except (ValueError, KeyError) as e:
            self.summary.setText(str(e))
            self.view.show_photo(self.im, None, l)

    def add_recipe(self, p, path):
        if path not in self.saved_paths:
            self.saved_paths.append(path)
            self.settings.setValue("presets", self.saved_paths)
        if p not in self.recipes:
            self.recipes.append(p)
            self.preset.addItem(p.name)
        idx = self.recipes.index(p)
        if self.preset.currentIndex() == idx:
            self.apply_preset()
        else:
            self.preset.setCurrentIndex(idx)
            self.apply_preset()

    def import_paper(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self, "Load paper preset", "", "Paper presets (*.toml)"
        )
        if path:
            try:
                self.add_recipe(Paper.load(path), path)
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
                self.notice.setText(f"Invalid preset • {e}")

    def save_paper(self):
        path, _ = W.QFileDialog.getSaveFileName(
            self,
            "Save preset • filename becomes the preset name",
            "",
            "Paper presets (*.toml)",
        )
        if path:
            try:
                if not path.endswith(".toml"):
                    raise ValueError("Choose a .toml filename")
                p = replace(self.paper(), name=Path(path).stem)
                p.save(path)
                self.add_recipe(p, path)
            except (ValueError, OSError) as e:
                self.notice.setText(str(e))

    def pick_profile(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self, "Printer profile", "", "ICC profiles (*.icc *.icm *.ICC *.ICM)"
        )
        if path:
            self.profile.setText(path)
            self.colour_changed()

    def dropped_photo(self, event):
        urls = event.mimeData().urls()
        if self.busy or len(urls) != 1 or not urls[0].isLocalFile():
            return None
        path = Path(urls[0].toLocalFile())
        if (
            path.suffix.lower() in {".jpg", ".jpeg", ".png", ".tiff", ".tif", ".svg"}
            and path.is_file()
        ):
            return str(path)
        return None

    def dragEnterEvent(self, event):
        if self.dropped_photo(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self.dropped_photo(event)
        if path:
            event.acceptProposedAction()
            self.open_photo(path)

    def choose(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self,
            "Open photograph",
            "",
            "Images (*.jpg *.jpeg *.tif *.tiff *.png *.JPG *.JPEG *.TIFF *.TIF *.PNG *.svg *.SVG)",
        )
        if path:
            self.open_photo(path)

    def colour_changed(self):
        if self.busy:
            return
        if self.mode.currentText() != "ICC" and self.proof.isChecked():
            self.proof.setChecked(False)
            return
        self.refresh()
        if self.photo and (self.proof.isChecked() or self.proofed):
            self.open_photo(self.photo)

    def open_photo(self, path):
        if self.busy:
            return
        proof = self.paper() if self.proof.isChecked() else None

        def display(result):
            self.im, self.dims, embedded = result
            if self.photo != path:
                self.pan = (0, 0)
            self.photo = path
            self.proofed = bool(proof)
            self.proof_recipe = proof
            self.filename.setText(
                f"{Path(path).name}    SVG   ·   sRGB"
                if Path(path).suffix.lower() == ".svg"
                else f"{Path(path).name}    {self.dims[0]} × {self.dims[1]}   ·   "
                + ("Embedded ICC" if embedded else "Assumed sRGB")
            )
            self.notice.setText(
                "Paper simulation • sRGB display"
                if proof
                else "Drag the photo to adjust placement"
            )

        self.start("Preparing preview…", lambda _: thumbnail(path, proof), display)

    def discover(self):
        def found(hosts):
            if not hosts:
                self.notice.setText(
                    "No PRO-200 found. Enter a hostname or IPv4 address."
                )
            else:
                host, ok = W.QInputDialog.getItem(
                    self, "Select printer", "PRO-200", hosts, 0, False
                )
                if ok:
                    self.host.setText(host)

        self.start("Looking for PRO-200…", lambda _: printer.discover(), found)

    def scroll_status(self):
        bar = self.side.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear_status(self):
        self.report = None
        self.levels.set_status(None)

    def status(self):
        self.clear_status()
        self.info.clear()
        host = self.host.text().strip()

        def show(st):
            self.report = st
            self.levels.set_status(st)
            QTimer.singleShot(0, self.scroll_status)
            trays = []
            for tray, fields in st.current_paper.items():
                key = fields.get("current_custom_papertype") or fields.get(
                    "currentpapertype", ""
                )
                medium = next((k for k, m in MEDIA.items() if m["uuid"] == key), key)
                tag = fields.get("currentpapersize", "")
                size = next((k for k, m in SIZES.items() if m["tag"] == tag), tag)
                name = {"inputbin_p1": "Top", "inputbin_p2": "Manual"}.get(tray, tray)
                trays.append(f"{name} • {size} {medium}")
            self.info.setText(
                "\n".join(
                    [part for part in [st.detail, st.support_code, *trays] if part]
                )
            )
            self.settings.setValue("host", host)
            try:
                printer.ready(st)
                self.notice.setText(
                    printer.registration_note(st, self.paper(), self.layout_spec())
                    or "Idle • Check loaded paper before printing"
                )
            except RuntimeError as e:
                self.notice.setText(str(e))

        self.start("Checking printer…", lambda _: printer.check(host), show)

    def export(self):
        dest, _ = W.QFileDialog.getSaveFileName(
            self, "Save a new offline print job", "", "Print job (*.job)"
        )
        if dest:
            args = self.photo, self.paper(), self.layout_spec()
            self.start(
                "Rendering…",
                lambda progress: job.export(dest, *args, progress),
                lambda _: self.notice.setText("Saved " + dest),
                True,
            )

    def confirm(self):
        if self.busy or not self.print_button.isEnabled():
            return
        host = self.host.text().strip()
        p, l = self.paper(), self.layout_spec()
        path = self.photo
        msg = (
            f"Send one sheet to PRO-200 at {host}?\n\n{Path(path).name}\n{p.name} • {p.media}\n"
            f"{FEEDS[p.feed]} • {l.size} • "
            + (f"Borderless ({l.extension})" if l.borderless else "Bordered")
            + f"\n{self.quality.currentText()} • {l.fit} • {p.mode}\n"
        )
        if p.mode == "ICC":
            msg += (
                f"{Path(p.profile).name}\n{p.intent} • BPC {'on' if p.bpc else 'off'}\n"
            )
        if l.borderless and l.geometry(*self.dims).white_edges:
            msg += "\nWarning • The photo leaves white edges on this sheet.\n"
        note = printer.registration_note(self.report, p, l)
        if note:
            msg += "\nLast status • advisory only\n" + note + "\n"
        msg += "\nConfirm the printer, loaded paper and orientation. Sending cannot be undone."
        answer = W.QMessageBox.question(
            self,
            "Confirm print",
            msg,
            W.QMessageBox.Yes | W.QMessageBox.Cancel,
            W.QMessageBox.Cancel,
        )
        if answer == W.QMessageBox.Yes:
            self.settings.setValue("host", host)
            self.start(
                "Rendering…",
                lambda progress: printer.print_one(host, path, p, l, progress),
                self.notice.setText,
                True,
            )

    def stop(self):
        self.worker.cancel.set()
        self.cancel.setEnabled(False)

    def on_progress(self, n):
        if n > 100:
            self.cancel.setEnabled(False)
            self.notice.setText("Sending • Do not disconnect")
        self.progress.setValue(min(100, n))

    def start(self, message, task, done, cancellable=False):
        if self.busy:
            return
        self.busy = True
        self.notice.setText(message)
        for w in (
            self.controls,
            self.open_button,
            self.rotate,
            self.proof,
            self.print_button,
            self.save,
        ):
            w.setEnabled(False)
        self.progress.setRange(0, 100 if cancellable else 0)
        self.progress.setValue(0)
        self.progress.show()
        self.cancel.setVisible(cancellable)
        self.cancel.setEnabled(True)
        self.worker = Worker(task)
        self.worker.progress.connect(self.on_progress)
        self.callback = done
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def finished(self):
        self.busy = False
        for w in (self.controls, self.open_button, self.rotate):
            w.setEnabled(True)
        self.progress.hide()
        self.cancel.hide()
        self.notice.clear()
        if self.worker.error:
            self.notice.setText(self.worker.error)
            self.proof.blockSignals(True)
            self.proof.setChecked(getattr(self, "proofed", False))
            self.proof.blockSignals(False)
        else:
            self.callback(self.worker.value)
        self.refresh()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            self.notice.setText("Wait for the current operation to finish")
        else:
            layout = asdict(self.layout_spec())
            del layout["pan"], layout["turns"]
            setup = {
                "preset": asdict(self.recipes[self.preset.currentIndex()]),
                "paper": asdict(self.paper()),
                "layout": layout,
                "linked": self.link.isChecked(),
            }
            self.settings.setValue("lastSetup", json.dumps(setup))
            self.settings.setValue("host", self.host.text().strip())
            event.accept()


def run(path, paper, options):
    import os

    if os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
    app = W.QApplication([])
    style_app(app)
    window = Window(path, paper, options=options)
    window.show()
    return app.exec()


def style_app(app):
    app.setDesktopFileName("canonprint-pro200")
    app.setApplicationDisplayName("CanonPrint PRO-200")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("canonprint.svg"))))
    app.setStyle("Fusion")
    app.setStyleSheet("""
    QGroupBox {font-weight:600; border:1px solid palette(mid);border-radius:7px;margin-top:12px;padding-top:12px;}
    QGroupBox::title {subcontrol-origin:margin;left:12px;padding:0 6px;}
    QPushButton,QComboBox,QLineEdit,QDoubleSpinBox {min-height:26px;}
    QPushButton {padding:2px 9px;}
    QPushButton#primary {min-width:6em;padding:4px 12px;font-weight:bold;border:1px solid palette(mid);border-radius:5px;}
    QPushButton#primary:enabled {background:#176659;color:white;border-color:#18594d;}
    """)
