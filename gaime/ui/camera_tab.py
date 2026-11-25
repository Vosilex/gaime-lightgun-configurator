from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoFrame, QVideoFrameFormat, QVideoSink
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from gaime.camera import is_gun_camera, yuyv_to_gray

PREFERRED = (640, 360)


class CameraTab(QWidget):
    """Read-only preview of the gun camera; capture runs only while the tab is visible."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        info = QLabel("Podgląd kamery pistoletu (tylko odczyt). Bez komend do pistoletu kamera "
                      "wysyła obraz testowy: przesuwające się poziome pasy.")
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
        self.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.stop()

    def start(self) -> None:
        if self.camera is not None:
            return
        dev = next((d for d in QMediaDevices.videoInputs() if is_gun_camera(d.description())), None)
        if dev is None:
            self.view.setText("Nie znaleziono kamery pistoletu (Dashine UVC).")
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
        self.stats.setText(f"{w}x{h} YUYV · pierwsze wiersze: {col0} · wiersze jednolite: {'tak (obraz testowy)' if uniform else 'nie'}")
