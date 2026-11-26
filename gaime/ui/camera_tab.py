from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoFrame, QVideoFrameFormat, QVideoSink
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QVBoxLayout, QWidget

from gaime.camera import camera_label, gun_cameras, yuyv_to_gray
from gaime.i18n import t

PREFERRED = (640, 360)


class CameraTab(QWidget):
    """Read-only preview of the gun camera; capture runs only while the tab is visible."""

    def __init__(self, engine=None, resolve_port=None):
        super().__init__()
        self.engine = engine
        self._resolve_port = resolve_port
        self._entries: list[tuple[str | None, object]] = []
        lay = QVBoxLayout(self)
        top = QFormLayout()
        self.camera_combo = QComboBox()
        self.camera_combo.activated.connect(lambda _i: self.restart())
        top.addRow(t("cam.select"), self.camera_combo)
        lay.addLayout(top)
        info = QLabel(t("cam.info"))
        info.setWordWrap(True)
        lay.addWidget(info)
        self.view = QLabel("—")
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumHeight(240)
        lay.addWidget(self.view, 1)
        self.stats = QLabel()
        lay.addWidget(self.stats)
        self.camera = None
        self.session = QMediaCaptureSession()
        self.sink = QVideoSink()
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._frame)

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

    def start(self) -> None:
        if self.camera is not None:
            return
        i = self.camera_combo.currentIndex()
        dev = self._entries[i][1] if 0 <= i < len(self._entries) else None
        if dev is None:
            self.view.setText(t("cam.missing"))
            return
        self.camera = QCamera(dev)
        fmt = next((f for f in dev.videoFormats()
                    if (f.resolution().width(), f.resolution().height()) == PREFERRED
                    and f.pixelFormat() == QVideoFrameFormat.Format_YUYV), None)
        if fmt is not None:
            self.camera.setCameraFormat(fmt)
        self.session.setCamera(self.camera)
        self.camera.start()

    def stop(self) -> None:
        if self.camera is not None:
            self.camera.stop()
            self.session.setCamera(None)
            self.camera = None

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
        col0 = gray[:6, 0].tolist()
        uniform = bool((gray.std(axis=1) == 0).all())
        self.stats.setText(t("cam.stats", w=w, h=h, rows=col0, uniform=t("cam.uniform_yes" if uniform else "cam.uniform_no")))
