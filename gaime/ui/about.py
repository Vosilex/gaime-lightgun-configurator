from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from gaime import APP_NAME, DONATE_URL, GITHUB_URL, __version__
from gaime.i18n import t
from gaime.ui.assets import app_icon, logo_pixmap


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("about.title"))
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(460)
        root = QHBoxLayout(self)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(96))
        logo.setAlignment(Qt.AlignTop)
        root.addWidget(logo)
        col = QVBoxLayout()
        title = QLabel(f"<h2 style='margin:0'>{APP_NAME}</h2>{t('about.version', version=__version__)}")
        col.addWidget(title)
        body = QLabel(t("about.body"))
        body.setWordWrap(True)
        col.addWidget(body)
        link = QLabel(f"<a href='{GITHUB_URL}'>{GITHUB_URL}</a><br>"
                      f"<a href='https://www.gnu.org/licenses/gpl-3.0.html'>GNU GPL v3.0</a>")
        link.setOpenExternalLinks(True)
        link.setTextInteractionFlags(Qt.TextBrowserInteraction)
        col.addWidget(link)
        donate = QLabel(f"{t('about.donate')}<br><a href='{DONATE_URL}'>{DONATE_URL}</a>")
        donate.setOpenExternalLinks(True)
        donate.setTextInteractionFlags(Qt.TextBrowserInteraction)
        col.addWidget(donate)
        close = QPushButton(t("about.close"))
        close.clicked.connect(self.accept)
        col.addWidget(close, alignment=Qt.AlignRight)
        root.addLayout(col, 1)
