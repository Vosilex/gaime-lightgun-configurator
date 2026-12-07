from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QLabel, QSizePolicy


class RefreshingComboBox(QComboBox):
    """A combo box that rebuilds its items right before its list opens (e.g. monitors plugged in meanwhile)."""

    def __init__(self, on_open: Callable[[], None], parent=None):
        super().__init__(parent)
        self._on_open = on_open

    def showPopup(self) -> None:  # noqa: N802 - Qt override
        self._on_open()
        super().showPopup()


class ElidedLabel(QLabel):
    """One line that never widens nor heightens its row: too long a text ends with "…" (full text in the tooltip)."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt override
        self._full = text
        self.setToolTip(text)
        self._elide()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(e)
        self._elide()

    def _elide(self) -> None:
        width = self.width() if self.width() > 0 else 10 ** 6
        super().setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, width))
