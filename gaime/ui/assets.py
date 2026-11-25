import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

ICON_NAME = "lightgun-config-icon-8bit"
STATUS_COLORS = {"ok": "#43a047", "warn": "#f9a825", "off": "#9e9e9e"}


def assets_dir() -> Path:
    if getattr(sys, "frozen", False):  # PyInstaller one-folder build
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "gaime" / "assets"
    return Path(__file__).resolve().parents[1] / "assets"


@lru_cache(maxsize=None)
def app_icon() -> QIcon:
    svg = assets_dir() / f"{ICON_NAME}.svg"
    png = assets_dir() / f"{ICON_NAME}.png"
    return QIcon(str(png if png.exists() else svg))


@lru_cache(maxsize=None)
def status_icon(status: str) -> QIcon:
    """App icon with a small status dot in the bottom-left corner (tray)."""
    base = app_icon().pixmap(64, 64)
    pm = QPixmap(base)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#10243a"), 4))
    p.setBrush(QColor(STATUS_COLORS.get(status, STATUS_COLORS["off"])))
    p.drawEllipse(2, 38, 24, 24)
    p.end()
    return QIcon(pm)


def logo_pixmap(size: int) -> QPixmap:
    return app_icon().pixmap(size, size).scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)
