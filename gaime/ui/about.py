from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from gaime import APP_NAME, GITHUB_URL, __version__
from gaime.i18n import t
from gaime.ui.assets import app_icon, logo_pixmap


class AboutDialog(QDialog):
    def __init__(self, parent=None, engine=None):
        super().__init__(parent)
        self.engine = engine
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
        buttons = QHBoxLayout()
        self.dependencies_button = QPushButton(t("dep.open"))  # other people's programs the program uses
        self.dependencies_button.clicked.connect(self.show_dependencies)
        buttons.addWidget(self.dependencies_button)
        buttons.addStretch(1)
        close = QPushButton(t("about.close"))
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        col.addLayout(buttons)
        root.addLayout(col, 1)

    def show_dependencies(self) -> None:
        from gaime.ui.dependencies_dialog import DependenciesDialog
        DependenciesDialog(self.engine, self).exec()
