import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPixmap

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


# 16x16 pixel-art crosshair ("#" = status colour; a dark outline is added around it)
CROSSHAIR = [
    ".......##.......",
    ".......##.......",
    ".....######.....",
    "....##.##.##....",
    "...##......##...",
    "..##........##..",
    "..#..........#..",
    "######.##.######",
    "######.##.######",
    "..#..........#..",
    "..##........##..",
    "...##......##...",
    "....##.##.##....",
    ".....######.....",
    ".......##.......",
    ".......##.......",
]
OUTLINE = "#10243a"


@lru_cache(maxsize=None)
def pixel_crosshair(status: str) -> QPixmap:
    """8-bit style tray icon: the crosshair in the status colour with a dark 1-pixel outline."""
    img = QImage(16, 16, QImage.Format_ARGB32)
    img.fill(0)
    color, outline = QColor(STATUS_COLORS.get(status, STATUS_COLORS["off"])), QColor(OUTLINE)
    for y, row in enumerate(CROSSHAIR):
        for x, c in enumerate(row):
            if c == "#":
                img.setPixelColor(x, y, color)
            elif ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5 > 4.6 and any(  # outline outside the ring only
                    0 <= x + i < 16 and 0 <= y + j < 16 and CROSSHAIR[y + j][x + i] == "#"
                    for i, j in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                img.setPixelColor(x, y, outline)
    return QPixmap.fromImage(img.scaled(64, 64, Qt.IgnoreAspectRatio, Qt.FastTransformation))


@lru_cache(maxsize=None)
def status_icon(status: str) -> QIcon:
    """Tray icon: pixel crosshair coloured by state (ok / warn / off)."""
    return QIcon(pixel_crosshair(status))


def logo_pixmap(size: int) -> QPixmap:
    return app_icon().pixmap(size, size).scaled(size, size, Qt.KeepAspectRatio, Qt.FastTransformation)
