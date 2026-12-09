from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from gaime.dependencies import LINKS, MISSING, OK, PARTIAL, RESTART, check
from gaime.i18n import t
from gaime.ui.assets import app_icon

STATE_COLOR = {OK: "#2e7d32", MISSING: "#c62828", RESTART: "#c62828", PARTIAL: "#f9a825"}


def state_text(dep) -> str:
    text = t(f"dep.state.{dep.state}")
    if dep.key == "vjoy" and dep.state == OK:
        text += " — " + (t("dep.vjoy.devices", devices=", ".join(map(str, dep.info))) if dep.info
                         else t("dep.vjoy.no_devices"))
    if dep.key == "winusb" and dep.info:
        text += " — " + ", ".join(f"{t('tab.gun_n', n=slot + 1)}: {driver or t('drv.unknown')}"
                                  for slot, driver in dep.info)
    return text


class DependenciesDialog(QDialog):
    """Programs and drivers by other authors the program uses: what each is for, whether it is installed,
    and its download page (no installers bundled)."""

    def __init__(self, engine=None, parent=None, checker=check):
        super().__init__(parent)
        self.engine, self._check = engine, checker
        self.setWindowTitle(t("dep.title"))
        self.setWindowIcon(app_icon())
        self.setFixedWidth(540)  # fixed width: the wrapped lines get their real height
        root = QVBoxLayout(self)
        intro = QLabel(t("dep.intro"))
        intro.setWordWrap(True)
        root.addWidget(intro)
        root.addSpacing(self.fontMetrics().height() // 2)
        self.list = QVBoxLayout()
        self.list.setSpacing(2)
        root.addLayout(self.list)
        root.addSpacing(self.fontMetrics().height() // 2)
        self.names: dict[str, QLabel] = {}
        self.states: dict[str, QLabel] = {}  # the same label as the name: state follows it on one line
        self.whats: dict[str, QLabel] = {}
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        recheck = QPushButton(t("dep.recheck"))
        recheck.clicked.connect(self.refresh)
        buttons.addWidget(recheck)
        close = QPushButton(t("close"))
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        root.addStretch(1)
        root.addLayout(buttons)
        self.refresh()
        self.resize(self.width(), self.layout().heightForWidth(self.width()))

    def refresh(self) -> None:
        for dep in self._check(self.engine):
            if dep.key not in self.names:  # "Name (required): state" over a grey line saying what it is for
                if self.names:
                    self.list.addSpacing(self.fontMetrics().height() // 2)
                head = QLabel()
                head.setWordWrap(True)
                url = LINKS[dep.key]
                what = QLabel(f"{t(f'dep.{dep.key}.what')}<br>{t('dep.download')} <a href='{url}'>{url}</a>")
                what.setWordWrap(True)
                what.setStyleSheet("color:#888;")
                what.setOpenExternalLinks(True)
                what.setTextInteractionFlags(Qt.TextBrowserInteraction)
                self.list.addWidget(head)
                self.list.addWidget(what)
                self.names[dep.key], self.whats[dep.key] = head, what
                self.states[dep.key] = head
            need = t(f"dep.{dep.need}")
            color = STATE_COLOR.get(dep.state, "#888")
            self.names[dep.key].setText(f"{t(f'dep.{dep.key}.name')} <span style='color:#888'>({need})</span>: "
                                        f"<span style='color:{color}'>{state_text(dep)}</span>")
