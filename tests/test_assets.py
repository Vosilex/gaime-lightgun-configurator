import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gaime.ui.assets import CROSSHAIR, STATUS_COLORS, pixel_crosshair  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_crosshair_grid_is_symmetric_16x16():
    assert len(CROSSHAIR) == 16 and all(len(row) == 16 for row in CROSSHAIR)
    assert CROSSHAIR == CROSSHAIR[::-1] and all(row == row[::-1] for row in CROSSHAIR)


def test_pixel_crosshair_uses_status_color_on_transparent_background(app):
    img = pixel_crosshair("ok").toImage()
    assert (img.width(), img.height()) == (64, 64)
    assert img.pixelColor(0, 32).alpha() == 0 or img.pixelColor(0, 0).alpha() == 0
    colors = {img.pixelColor(x, y).name() for x in range(64) for y in range(64) if img.pixelColor(x, y).alpha()}
    assert QColor(STATUS_COLORS["ok"]).name() in colors
    assert QColor(STATUS_COLORS["warn"]).name() not in colors
