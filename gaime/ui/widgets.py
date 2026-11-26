from typing import Callable

from PySide6.QtWidgets import QComboBox


class RefreshingComboBox(QComboBox):
    """A combo box that rebuilds its items right before its list opens (e.g. monitors plugged in meanwhile)."""

    def __init__(self, on_open: Callable[[], None], parent=None):
        super().__init__(parent)
        self._on_open = on_open

    def showPopup(self) -> None:  # noqa: N802 - Qt override
        self._on_open()
        super().showPopup()
