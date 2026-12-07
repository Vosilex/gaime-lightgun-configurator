import time
from collections import deque

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication, QImage, QPixmap
from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoFrame, QVideoFrameFormat, QVideoSink
from PySide6.QtWidgets import (QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from gaime.camera import (camera_label, camera_report, gun_cameras, pick_format, report_text, resolution_choices,
                          resolution_label, yuyv_to_gray)
from gaime.i18n import t

PREVIEW_WIDTH = 320  # the preview's least width while the information panel is unfolded


class CameraTab(QWidget):
    """Read-only preview of the gun camera; capture runs only while the tab is visible."""

    def __init__(self, engine=None, resolve_port=None, read_usb=None, windows_info=None, clock=time.monotonic,
                 save_config=lambda: None, on_info_toggled=None):
        super().__init__()
        self.engine = engine
        self.save_config = save_config
        self.on_info_toggled = on_info_toggled  # the settings window refits its width
        self._resolve_port = resolve_port
        self._read_usb = read_usb
        self._windows_info = windows_info
        self._clock = clock
        self._entries: list[tuple[str | None, object]] = []
        self._reports: dict[str, str] = {}  # camera id -> report text (read once, USB descriptors are static)
        self._times: deque[float] = deque()
        self._frames = 0
        lay = QVBoxLayout(self)
        top = QFormLayout()
        self.camera_combo = QComboBox()
        self.camera_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)  # long names: no widening
        self.camera_combo.setMinimumContentsLength(16)
        self.camera_combo.activated.connect(lambda _i: self.restart())
        top.addRow(t("cam.select"), self.camera_combo)
        self.resolution_combo = QComboBox()  # our preview only: games choose their own format when they open the camera
        self.resolution_combo.activated.connect(lambda _i: self.resolution_chosen())
        res_row = QHBoxLayout()
        res_row.addWidget(self.resolution_combo)
        res_row.addStretch(1)
        # fold / unfold the stream + device information panel, which comes out on the right
        self.info_toggle = QPushButton()
        self.info_toggle.setCheckable(True)
        self.info_toggle.toggled.connect(self.info_toggled)
        res_row.addWidget(self.info_toggle)
        top.addRow(t("cam.resolution"), res_row)
        lay.addLayout(top)
        info = QLabel(t("cam.info"))
        info.setWordWrap(True)
        lay.addWidget(info)
        cols = QHBoxLayout()
        lay.addLayout(cols, 1)

        left = QVBoxLayout()
        cols.addLayout(left, 1)
        self.view = QLabel("—")
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(1, 160)  # grows with the window; small enough for a 720p (TV at 150 %) screen
        # the frame is scaled to the view: without this the view would grow to the frame, frame after frame
        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        left.addWidget(self.view, 1)
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        stream = QGroupBox(t("cam.stream"))
        form = QFormLayout(stream)
        self.stream_values: dict[str, QLabel] = {}
        for key in ("resolution", "fps", "frames", "brightness", "rows", "uniform"):
            value = QLabel("—")
            value.setFont(mono)  # fixed-width digits: changing numbers never shift the text
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.stream_values[key] = value
            form.addRow(t(f"cam.s.{key}"), value)
        self.info_panel = QWidget()  # folded by default: the preview alone keeps the window narrow
        panel = QVBoxLayout(self.info_panel)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.addWidget(stream)

        device = QGroupBox(t("cam.device"))
        right = QVBoxLayout(device)
        note = QLabel(t("cam.device_note"))
        note.setWordWrap(True)
        note.setStyleSheet("color:#888;")
        right.addWidget(note)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setFont(mono)
        self.report.setLineWrapMode(QPlainTextEdit.NoWrap)
        right.addWidget(self.report, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        reread = QPushButton(t("cam.reread"))
        reread.clicked.connect(self.reread)
        buttons.addWidget(reread)
        copy = QPushButton(t("cam.copy"))
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.report.toPlainText()))
        buttons.addWidget(copy)
        right.addLayout(buttons)
        panel.addWidget(device, 1)
        cols.addWidget(self.info_panel, 1)
        self.set_info_shown(bool(engine is not None and engine.config.camera_info_shown))

        self.camera = None
        self.session = QMediaCaptureSession()
        self.sink = QVideoSink()
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._frame)

    # Only the shown tab sizes the window: hidden, the (wide) camera tab must not keep the gun tabs wide.
    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return super().sizeHint() if self.isVisible() else QSize(0, 0)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return super().minimumSizeHint() if self.isVisible() else QSize(0, 0)

    def set_info_shown(self, on: bool) -> None:
        # unfolded, the preview keeps its width and the panel widens the window (instead of halving the preview)
        keep = self.view.width() if self.isVisible() and not self.info_panel.isVisible() else PREVIEW_WIDTH
        self.view.setMinimumWidth(max(keep, PREVIEW_WIDTH) if on else 1)
        self.info_panel.setVisible(on)
        self.info_toggle.blockSignals(True)
        self.info_toggle.setChecked(on)
        self.info_toggle.blockSignals(False)
        self.info_toggle.setText(t("cam.info.hide" if on else "cam.info.show"))

    def info_toggled(self, on: bool) -> None:
        self.set_info_shown(on)
        if self.engine is not None:
            self.engine.config.camera_info_shown = on
            self.save_config()
        if self.on_info_toggled is not None:
            self.on_info_toggled(on)

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_cameras()
        self.start()

    def refresh_cameras(self) -> None:
        resolve = self._resolve_port
        if resolve is None:
            from gaime.devices import parent_port_id as resolve
        self.populate(gun_cameras(QMediaDevices.videoInputs(), resolve))

    def populate(self, entries: list[tuple[str | None, object]]) -> None:
        """Fill the selector with gun cameras, labelled 'Port USB 3 — Pistolet 2'; keeps the current choice."""
        current = self.camera_combo.currentData()
        self._entries = list(entries)
        self.camera_combo.blockSignals(True)
        self.camera_combo.clear()
        for i, (port, _dev) in enumerate(self._entries):
            slot = self.engine.slot_for_port(port) if (self.engine and port) else None
            self.camera_combo.addItem(camera_label(port, slot), i)
        keep = next((i for i, (port, _d) in enumerate(self._entries) if port is not None and port == current), 0)
        self.camera_combo.setCurrentIndex(keep if self._entries else -1)
        self.camera_combo.blockSignals(False)
        for i, (port, _d) in enumerate(self._entries):
            self.camera_combo.setItemData(i, port)

    def restart(self) -> None:
        self.stop()
        self.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.stop()

    def _current(self) -> tuple[str | None, object]:
        i = self.camera_combo.currentIndex()
        return self._entries[i] if 0 <= i < len(self._entries) else (None, None)

    def start(self) -> None:
        if self.camera is not None:
            return
        port, dev = self._current()
        self._times.clear()
        self._frames = 0
        for value in self.stream_values.values():
            value.setText("—")
        if dev is None:
            self.view.setText(t("cam.missing"))
            self.report.setPlainText("")
            self.fill_resolutions([])
            return
        self.show_report(port, dev)
        self.fill_resolutions(dev.videoFormats())
        self.camera = QCamera(dev)
        fmt = pick_format(dev.videoFormats(), self._resolution())
        if fmt is not None:
            self.camera.setCameraFormat(fmt)
        self.session.setCamera(self.camera)
        self.camera.start()

    def _resolution(self) -> tuple[int, int]:
        return tuple(self.engine.config.camera_resolution) if self.engine is not None else (640, 360)

    def fill_resolutions(self, formats) -> None:
        """The camera's YUYV resolutions; the saved one is selected (or 640x360 if the camera lacks it)."""
        choices = resolution_choices(formats)
        fmt = pick_format(formats, self._resolution())
        current = (fmt.resolution().width(), fmt.resolution().height()) if fmt is not None else None
        self.resolution_combo.blockSignals(True)
        self.resolution_combo.clear()
        for res, fps in choices:
            self.resolution_combo.addItem(resolution_label(res, fps), list(res))
            if res == current:
                self.resolution_combo.setCurrentIndex(self.resolution_combo.count() - 1)
        self.resolution_combo.setEnabled(bool(choices))
        self.resolution_combo.blockSignals(False)

    def resolution_chosen(self) -> None:
        res = self.resolution_combo.currentData()
        if res is None or self.engine is None or list(res) == list(self.engine.config.camera_resolution):
            return
        self.engine.config.camera_resolution = list(res)
        self.save_config()
        self.restart()

    def stop(self) -> None:
        if self.camera is not None:
            self.camera.stop()
            self.session.setCamera(None)
            self.camera = None

    # device information ---------------------------------------------------------------------------
    def show_report(self, port: str | None, dev) -> None:
        from gaime.devices import path_to_instance_id
        instance_id = path_to_instance_id(bytes(dev.id()).decode(errors="replace"))
        if instance_id not in self._reports:
            read_usb, windows_info = self._read_usb, self._windows_info
            if read_usb is None or windows_info is None:
                from gaime import usb_info
                read_usb = read_usb or usb_info.read_usb
                windows_info = windows_info or usb_info.windows_info
            from gaime.usb_info import UsbRead
            try:
                usb = read_usb(port) if port else None
            except OSError as e:
                usb = UsbRead(error=str(e))
            try:
                win = windows_info(instance_id)
            except OSError:
                win = {}
            self._reports[instance_id] = report_text(camera_report(usb, win, dev.videoFormats()))
        self.report.setPlainText(self._reports[instance_id])

    def reread(self) -> None:
        self._reports.clear()
        port, dev = self._current()
        if dev is not None:
            self.show_report(port, dev)

    # stream -----------------------------------------------------------------------------------------
    def _frame(self, frame: QVideoFrame) -> None:
        if frame.pixelFormat() != QVideoFrameFormat.Format_YUYV or not frame.map(QVideoFrame.ReadOnly):
            return
        try:
            w, h, stride = frame.width(), frame.height(), frame.bytesPerLine(0)
            gray = yuyv_to_gray(bytes(frame.bits(0)), w, h, stride)
        finally:
            frame.unmap()
        img = QImage(gray.data, gray.shape[1], gray.shape[0], gray.shape[1], QImage.Format_Grayscale8).copy()
        self.view.setPixmap(QPixmap.fromImage(img).scaled(self.view.size(), Qt.KeepAspectRatio))
        self.show_stats(w, h, gray)

    def show_stats(self, w: int, h: int, gray) -> None:
        now = self._clock()
        self._frames += 1
        self._times.append(now)
        while self._times and now - self._times[0] > 1.0:
            self._times.popleft()
        fps = (len(self._times) - 1) / (self._times[-1] - self._times[0]) if len(self._times) > 1 \
            and self._times[-1] > self._times[0] else 0.0
        uniform = bool((gray.std(axis=1) == 0).all())
        v = self.stream_values
        v["resolution"].setText(f"{w}×{h} YUYV")
        v["fps"].setText(f"{fps:5.1f}")
        v["frames"].setText(f"{self._frames:7d}")
        v["brightness"].setText(f"{int(gray.min()):3d} / {gray.mean():5.1f} / {int(gray.max()):3d}")
        v["rows"].setText(" ".join(f"{int(x):3d}" for x in gray[:6, 0]))
        v["uniform"].setText(t("cam.uniform_yes" if uniform else "cam.uniform_no"))
