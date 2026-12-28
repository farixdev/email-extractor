"""Desktop app."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import APP_NAME, AUTHOR, AUTHOR_URL, REPO_URL, __version__
from .core import Settings, SiteResult, run_batch
from .files import Table, parse_list, read_csv, read_exclusions, save_emails, save_merged

ASSETS = Path(__file__).parent / "assets"

STYLE = """
* { font-family: "Segoe UI", "Inter", "Helvetica Neue", Arial; font-size: 13px; color: #111; }
QMainWindow, QDialog, #body, QScrollArea, #panel { background: #fff; }
#header { background: #111; }
#header QLabel { color: #fff; }
#brand { font-size: 17px; font-weight: 600; }
#panelWrap { border: none; border-right: 1px solid #E4E4E0; }
#section { font-size: 14px; font-weight: 600; }
#muted { color: #63635E; }
#title { font-size: 20px; font-weight: 600; }
QPushButton { background: #fff; border: 1px solid #C9C9C3; border-radius: 6px; padding: 7px 14px; }
QPushButton:hover { background: #F5F5F1; border-color: #111; }
QPushButton:focus { border: 2px solid #111; padding: 6px 13px; }
QPushButton:disabled { color: #9A9A94; background: #F5F5F1; border-color: #E4E4E0; }
QPushButton#primary { background: #FFD400; border-color: #FFD400; font-weight: 600; padding: 10px 14px; }
QPushButton#primary:hover { background: #F2C900; }
QPushButton#primary:focus { border: 2px solid #111; padding: 9px 13px; }
QPushButton#primary:disabled { background: #F5F5F1; border-color: #E4E4E0; color: #9A9A94; }
#header QPushButton { background: transparent; color: #fff; border-color: transparent; }
#header QPushButton:hover { color: #FFD400; }
#header QPushButton:focus { border: 2px solid #FFD400; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {
  background: #fff; border: 1px solid #C9C9C3; border-radius: 6px; padding: 6px 8px;
  selection-background-color: #FFD400; selection-color: #111; }
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: #111; }
QAbstractSpinBox QLineEdit { border: none; padding: 0 8px; background: transparent; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width: 0; height: 0; border: none; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url(ASSETS/down.svg); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: #fff; selection-background-color: #FFF3B0; selection-color: #111; }
QCheckBox { spacing: 8px; padding: 2px 0; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #8A8A84; border-radius: 4px; background: #fff; }
QCheckBox::indicator:checked { background: #FFD400; border-color: #111; image: url(ASSETS/check.svg); }
QCheckBox:focus { text-decoration: underline; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; padding: 8px 2px; margin-right: 22px; color: #63635E; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: #111; font-weight: 600; border-bottom-color: #FFD400; }
QTableWidget { background: #fff; border: 1px solid #E4E4E0; border-radius: 6px; gridline-color: transparent; outline: none; }
QTableWidget::item { padding: 0 6px; border-bottom: 1px solid #EFEFEB; }
QTableWidget::item:selected { background: #FFF3B0; color: #111; }
QHeaderView::section { background: #F5F5F1; border: none; border-bottom: 1px solid #E4E4E0; padding: 8px 10px; font-weight: 600; }
QProgressBar { background: #EFEFEB; border: none; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: #FFD400; border-radius: 3px; }
QScrollBar:vertical { width: 10px; background: transparent; }
QScrollBar::handle:vertical { background: #C9C9C3; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
"""

TERMS = """
<p>Email Extractor reads public web pages and lists the contact addresses printed on them.
You decide which websites to read and what to do with the results, so you are responsible for both.</p>
<p><b>Use it for</b> your own websites, business contacts with a lawful reason,
research you are permitted to do, and cleaning up lists you already hold.</p>
<p><b>Do not use it for</b> spam, phishing, harassment, stalking, selling personal data,
or reading websites whose terms forbid it.</p>
<p><b>Know your rules.</b> GDPR, UK GDPR, PECR, CAN-SPAM, CASL and similar laws can apply even when
an address is public. Say who you are, honour opt-outs and delete data you do not need.</p>
<p><b>Your data stays here.</b> There is no account, tracking or upload. The app contacts only the
websites you list, any site they redirect to, and your DNS service to check mail domains.</p>
"""


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class PagedTable(QWidget):
    """A table with search, a filter, sorting and pages."""

    def __init__(self, headers, widths, filter_col, filter_label, empty_text):
        super().__init__()
        self.rows, self.view, self.page = [], [], 0
        self.filter_col, self.sort_col, self.sort_desc = filter_col, -1, False
        self.filter_label, self.empty_text = filter_label, empty_text

        self.search = QLineEdit(placeholderText="Search")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refilter)
        self.filter = QComboBox()
        self.filter.addItem(filter_label)
        self.filter.setMinimumWidth(150)
        self.filter.setAccessibleName(filter_label)
        self.filter.currentIndexChanged.connect(self.refilter)

        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        head = self.table.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        head.setHighlightSections(False)
        head.setSectionsClickable(True)
        head.sectionClicked.connect(self.sort_by)
        for i, width in enumerate(widths):
            if width:
                self.table.setColumnWidth(i, width)
            else:
                head.setSectionResizeMode(i, QHeaderView.Stretch)

        self.empty = label(empty_text, "muted", True)
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setParent(self.table.viewport())
        overlay = QVBoxLayout(self.table.viewport())
        overlay.addWidget(self.empty)

        self.range = label("", "muted")
        self.page_label = label("")
        self.size = QComboBox()
        self.size.addItems(["25", "50", "100", "250"])
        self.size.setAccessibleName("Rows per page")
        self.size.currentIndexChanged.connect(lambda: self.go(0))
        self.buttons = []
        for text, target in (("First", lambda: 0), ("Previous", lambda: self.page - 1),
                             ("Next", lambda: self.page + 1), ("Last", lambda: self.pages - 1)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, t=target: self.go(t()))
            self.buttons.append(button)

        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.filter)
        foot = QHBoxLayout()
        foot.addWidget(self.range)
        foot.addStretch()
        foot.addWidget(label("Rows per page", "muted"))
        foot.addWidget(self.size)
        foot.addSpacing(12)
        for widget in (*self.buttons[:2], self.page_label, *self.buttons[2:]):
            foot.addWidget(widget)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 12, 0, 0)
        box.setSpacing(10)
        box.addLayout(top)
        box.addWidget(self.table, 1)
        box.addLayout(foot)
        self.refilter()

    @property
    def pages(self) -> int:
        size = int(self.size.currentText())
        return max(1, -(-len(self.view) // size))

    def clear(self):
        self.rows = []
        self.filter.blockSignals(True)
        self.filter.clear()
        self.filter.addItem(self.filter_label)
        self.filter.blockSignals(False)
        self.search.clear()
        self.refilter()

    def add_rows(self, rows):
        for row in rows:
            self.rows.append(row)
            if self.filter.findText(str(row[self.filter_col])) < 0:
                self.filter.addItem(str(row[self.filter_col]))
        self.refilter(keep_page=True)

    def refilter(self, *_, keep_page=False):
        words = self.search.text().lower().split()
        choice = self.filter.currentText() if self.filter.currentIndex() > 0 else None
        self.view = [r for r in self.rows
                     if (choice is None or str(r[self.filter_col]) == choice)
                     and all(any(w in str(c).lower() for c in r) for w in words)]
        if self.sort_col >= 0:
            self.view.sort(key=lambda r: r[self.sort_col], reverse=self.sort_desc)
        self.go(self.page if keep_page else 0)

    def sort_by(self, col):
        self.sort_desc = not self.sort_desc if col == self.sort_col else False
        self.sort_col = col
        self.table.horizontalHeader().setSortIndicatorShown(True)
        self.table.horizontalHeader().setSortIndicator(
            col, Qt.DescendingOrder if self.sort_desc else Qt.AscendingOrder)
        self.refilter()

    def go(self, page):
        self.page = min(max(page, 0), self.pages - 1)
        size, total = int(self.size.currentText()), len(self.view)
        start = self.page * size
        shown = self.view[start:start + size]
        self.table.setRowCount(len(shown))
        for y, row in enumerate(shown):
            for x, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                self.table.setItem(y, x, item)
        self.empty.setVisible(not shown)
        self.empty.setText("Nothing matches this search." if self.rows else self.empty_text)
        self.range.setText(f"{start + 1}\u2013{start + len(shown)} of {total}" if total else "0 results")
        self.page_label.setText(f"Page {self.page + 1} of {self.pages}")
        for button in self.buttons[:2]:
            button.setEnabled(self.page > 0)
        for button in self.buttons[2:]:
            button.setEnabled(self.page < self.pages - 1)

    def selected_text(self) -> str:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return "\n".join(self.table.item(r, 0).text() for r in rows)


class Worker(QThread):
    result = Signal(object)

    def __init__(self, sites, settings):
        super().__init__()
        self.sites, self.settings, self.stop = sites, settings, threading.Event()

    def run(self):
        run_batch(self.sites, self.settings, self.stop, self.result.emit)


class TermsDialog(QDialog):
    def __init__(self, parent=None, ask=False):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setFixedWidth(560)
        box = QVBoxLayout(self)
        box.setContentsMargins(28, 24, 28, 24)
        box.setSpacing(12)
        box.addWidget(label("Use it responsibly" if ask else "Privacy and responsible use", "title"))
        text = label(TERMS, wrap=True)
        text.setTextFormat(Qt.RichText)
        box.addWidget(text)
        if ask:
            agree = QCheckBox("I will use Email Extractor lawfully and respect opt-outs")
            box.addWidget(agree)
            buttons = QDialogButtonBox()
            start = buttons.addButton("Continue", QDialogButtonBox.AcceptRole)
            start.setObjectName("primary")
            start.setEnabled(False)
            agree.toggled.connect(start.setEnabled)
            buttons.addButton("Quit", QDialogButtonBox.RejectRole)
        else:
            box.addWidget(label(f"Version {__version__}. Made for you by {AUTHOR}.", "muted"))
            buttons = QDialogButtonBox()
            buttons.addButton("Close", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)


class PasteDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paste websites")
        self.resize(460, 340)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 20, 20, 20)
        box.addWidget(label("One website per line, for example acme.com"))
        self.text = QPlainTextEdit()
        box.addWidget(self.text)
        buttons = QDialogButtonBox()
        buttons.addButton("Use these websites", QDialogButtonBox.AcceptRole).setObjectName("primary")
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)


class MainWindow(QMainWindow):
    def __init__(self, store: QSettings):
        super().__init__()
        self.store = store
        self.source: Table | None = None
        self.pasted: list[str] = []
        self.exclusions: frozenset[str] = frozenset()
        self.results: dict[str, SiteResult] = {}
        self.sites: list[str] = []
        self.run_source: tuple[Table, str] | None = None
        self.unique: set[str] = set()
        self.worker: Worker | None = None
        self.unsaved = False

        self.setWindowTitle(APP_NAME)
        self.resize(1240, 780)
        self.setMinimumSize(980, 600)
        body = QWidget(objectName="body")
        self.setCentralWidget(body)
        page = QVBoxLayout(body)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self._header())
        columns = QHBoxLayout()
        columns.setSpacing(0)
        columns.addWidget(self._panel())
        columns.addWidget(self._main(), 1)
        page.addLayout(columns, 1)
        self._load()
        self._refresh()

    # ---------------------------------------------------------- layout

    def _header(self):
        bar = QFrame(objectName="header")
        row = QHBoxLayout(bar)
        row.setContentsMargins(20, 10, 12, 10)
        logo = QLabel()
        pixmap = QPixmap(str(ASSETS / "icon.png")).scaled(
            64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pixmap.setDevicePixelRatio(2)
        logo.setPixmap(pixmap)
        row.addWidget(logo)
        row.addSpacing(6)
        row.addWidget(label(APP_NAME, "brand"))
        row.addStretch()
        for text, action in (("Privacy and use", lambda: TermsDialog(self).exec()),
                             ("Guide", lambda: open_url(REPO_URL + "#readme")),
                             (f"Made for you by {AUTHOR}", lambda: open_url(AUTHOR_URL))):
            button = QPushButton(text)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, a=action: a())
            row.addWidget(button)
        return bar

    def _panel(self):
        panel = QWidget(objectName="panel")
        box = QVBoxLayout(panel)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(8)

        box.addWidget(label("Websites", "section"))
        row = QHBoxLayout()
        self.open_btn, self.paste_btn = QPushButton("Open CSV"), QPushButton("Paste list")
        self.open_btn.clicked.connect(self.choose_csv)
        self.paste_btn.clicked.connect(self.paste)
        row.addWidget(self.open_btn)
        row.addWidget(self.paste_btn)
        box.addLayout(row)
        self.source_label = label("", "muted", True)
        box.addWidget(self.source_label)
        self.column = QComboBox()
        self.column.setAccessibleName("Website column")
        self.column.currentIndexChanged.connect(self._refresh)
        box.addWidget(self.column)

        box.addSpacing(12)
        box.addWidget(label("Crawl", "section"))
        d = Settings()
        grid = QGridLayout()
        grid.setVerticalSpacing(8)
        self.spins = {}
        for y, (key, text, kind, low, high, step, tip) in enumerate((
            ("max_pages", "Pages per website", QSpinBox, 1, 100, 1, "Contact pages are read first."),
            ("depth", "Link depth", QSpinBox, 0, 5, 1, "0 reads only the address you give."),
            ("workers", "Websites at once", QSpinBox, 1, 32, 1, "Higher is faster and uses more bandwidth."),
            ("delay", "Delay (seconds)", QDoubleSpinBox, 0.2, 60, 0.1, "Pause between requests to one website."),
            ("timeout", "Timeout (seconds)", QDoubleSpinBox, 2, 120, 1, "How long to wait for a page."),
        )):
            spin = kind()
            spin.setRange(low, high)
            spin.setSingleStep(step)
            if kind is QDoubleSpinBox:
                spin.setDecimals(1)
            spin.setValue(getattr(d, key))
            spin.setFixedWidth(72)
            spin.setAlignment(Qt.AlignRight)
            spin.setToolTip(tip)
            name = label(text)
            name.setToolTip(tip)
            name.setBuddy(spin)
            grid.addWidget(name, y, 0)
            grid.addWidget(spin, y, 1)
            self.spins[key] = spin
        grid.setColumnStretch(0, 1)
        box.addLayout(grid)

        box.addSpacing(12)
        box.addWidget(label("Results", "section"))
        self.checks = {}
        for key, text, tip in (
            ("verify_domains", "Check mail domains", "Drops addresses whose domain cannot receive mail (DNS lookup)."),
            ("role_only", "Role addresses only", "Keeps info@, sales@ and similar. Best for privacy."),
            ("same_domain_only", "Website's own domain only", "Drops addresses on other domains, such as gmail.com."),
            ("allow_bad_certs", "Allow invalid certificates", "Reads websites with broken HTTPS. Less safe."),
        ):
            check = QCheckBox(text)
            check.setToolTip(tip)
            check.setChecked(getattr(d, key))
            box.addWidget(check)
            self.checks[key] = check
        self.exclude_btn = QPushButton("Add do-not-contact list")
        self.exclude_btn.setToolTip("A text file with one email or domain per line to leave out.")
        self.exclude_btn.clicked.connect(self.choose_exclusions)
        box.addWidget(self.exclude_btn)
        box.addStretch()

        scroll = QScrollArea(objectName="panelScroll")
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.start_btn = QPushButton("Find emails", objectName="primary")
        self.start_btn.clicked.connect(self.toggle_run)
        wrap = QFrame(objectName="panelWrap")
        wrap.setFixedWidth(290)
        outer = QVBoxLayout(wrap)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll, 1)
        foot = QHBoxLayout()
        foot.setContentsMargins(20, 4, 20, 18)
        foot.addWidget(self.start_btn)
        outer.addLayout(foot)
        return wrap

    def _main(self):
        main = QWidget()
        box = QVBoxLayout(main)
        box.setContentsMargins(24, 18, 24, 18)
        box.setSpacing(10)
        top = QHBoxLayout()
        self.summary = label("", "title")
        top.addWidget(self.summary)
        top.addStretch()
        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setToolTip("Copies the selected rows, or every email shown by the current filter.")
        self.copy_btn.clicked.connect(self.copy)
        self.merge_btn = QPushButton("Export original CSV + emails")
        self.merge_btn.clicked.connect(lambda: self.export(True))
        self.export_btn = QPushButton("Export emails")
        self.export_btn.clicked.connect(lambda: self.export(False))
        for button in (self.copy_btn, self.merge_btn, self.export_btn):
            top.addWidget(button)
        box.addLayout(top)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        box.addWidget(self.progress)
        self.status = label("", "muted")
        box.addWidget(self.status)

        self.emails = PagedTable(
            ["Email", "Website", "Type", "Source", "Mail domain", "Found on"],
            [235, 175, 80, 120, 105, 0], 2, "All types",
            "Open a CSV or paste a list of websites, then press Find emails.")
        self.websites = PagedTable(
            ["Website", "Status", "Emails", "Pages read", "Detail"],
            [300, 110, 80, 100, 0], 1, "All statuses",
            "Each website and its outcome will be listed here.")
        self.tabs = QTabWidget()
        self.tabs.addTab(self.emails, "Emails")
        self.tabs.addTab(self.websites, "Websites")
        box.addWidget(self.tabs, 1)
        return main

    # ----------------------------------------------------------- input

    def choose_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open CSV", "", "CSV files (*.csv *.tsv *.txt);;All files (*)")
        if path:
            self.load_csv(path)

    def load_csv(self, path):
        try:
            table = read_csv(path)
        except (OSError, ValueError) as err:
            QMessageBox.warning(self, APP_NAME, f"This file could not be read.\n{err}")
            return
        self.source, self.pasted = table, []
        self.source_name = Path(path).name
        self.column.blockSignals(True)
        self.column.clear()
        self.column.addItems(table.headers)
        guess = table.guess_column()
        self.column.setCurrentIndex(table.headers.index(guess) if guess else -1)
        self.column.setPlaceholderText("Choose the website column")
        self.column.blockSignals(False)
        self._refresh()

    def paste(self):
        dialog = PasteDialog(self)
        if dialog.exec() and (sites := parse_list(dialog.text.toPlainText())):
            self.set_sites(sites)

    def set_sites(self, sites):
        self.source, self.pasted = None, sites
        self._refresh()

    def choose_exclusions(self):
        if self.exclusions:
            self.exclusions = frozenset()
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Do-not-contact list", "", "Text files (*.txt *.csv);;All files (*)")
            if not path:
                return
            try:
                self.exclusions = read_exclusions(path)
            except (OSError, ValueError) as err:
                QMessageBox.warning(self, APP_NAME, f"This file could not be read.\n{err}")
        self._refresh()

    def pending_sites(self) -> list[str]:
        if self.source and self.column.currentIndex() >= 0:
            return list(dict.fromkeys(s for s in self.source.column(self.column.currentText()) if s))
        return self.pasted

    # ------------------------------------------------------------- run

    def settings(self) -> Settings:
        return Settings(**{k: s.value() for k, s in self.spins.items()},
                        **{k: c.isChecked() for k, c in self.checks.items()},
                        exclusions=self.exclusions)

    def toggle_run(self):
        if self.worker:
            self.worker.stop.set()
            self.start_btn.setEnabled(False)
            self.start_btn.setText("Stopping")
            return
        if not self._confirm_discard():
            return
        self._save()
        self.sites = self.pending_sites()
        self.run_source = (self.source, self.column.currentText()) if self.source else None
        self.results, self.unique, self.unsaved = {}, set(), False
        self.emails.clear()
        self.websites.clear()
        self.worker = Worker(self.sites, self.settings())
        self.worker.result.connect(self.on_result)
        self.worker.finished.connect(self.on_finished)
        self.worker.start()
        self._refresh()

    def on_result(self, result: SiteResult):
        self.results[result.website] = result
        self.unique.update(e.email for e in result.emails)
        self.unsaved |= bool(result.emails)
        self.emails.add_rows([[e.email, result.website, e.kind, e.source, e.domain_status, e.page]
                              for e in result.emails])
        self.websites.add_rows([[result.website, result.status, len(result.emails),
                                 result.pages, result.detail]])
        self._refresh()

    def on_finished(self):
        self.worker = None
        self._refresh()

    def _refresh(self, *_):
        busy, done, total = self.worker is not None, len(self.results), len(self.sites)
        pending = self.pending_sites()
        if self.source:
            text = f"{self.source_name}: {plural(len(pending), 'website')}" if self.column.currentIndex() >= 0 \
                else f"{self.source_name}: which column has the websites?"
        else:
            text = f"{plural(len(pending), 'website')} pasted" if pending else "No websites yet"
        self.source_label.setText(text)
        self.column.setVisible(self.source is not None)
        self.exclude_btn.setText(f"Remove do-not-contact list ({len(self.exclusions)})"
                                 if self.exclusions else "Add do-not-contact list")
        if not (busy and self.worker.stop.is_set()):
            self.start_btn.setText("Stop" if busy else "Find emails")
            self.start_btn.setEnabled(busy or bool(pending))
        for widget in (self.open_btn, self.paste_btn, self.column, self.exclude_btn,
                       *self.spins.values(), *self.checks.values()):
            widget.setEnabled(not busy)
        count = len(self.unique)
        self.summary.setText(plural(count, "email"))
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        failed = sum(r.status in ("Failed", "Blocked") for r in self.results.values())
        note = f", {failed} could not be read" if failed else ""
        self.status.setText(f"{done} of {total} websites {'read' if busy else 'finished'}{note}"
                            if total else "Ready")
        self.tabs.setTabText(0, f"Emails ({len(self.emails.rows)})")
        self.tabs.setTabText(1, f"Websites ({done})")
        for button in (self.copy_btn, self.export_btn):
            button.setEnabled(count > 0 and not busy)
        self.merge_btn.setVisible(self.source is not None or self.run_source is not None)
        self.merge_btn.setEnabled(done > 0 and not busy and self.run_source is not None)

    # ---------------------------------------------------------- output

    def copy(self):
        text = self.emails.selected_text() or "\n".join(dict.fromkeys(r[0] for r in self.emails.view))
        QApplication.clipboard().setText(text)
        self.status.setText(f"Copied {plural(len(text.splitlines()), 'email')}")

    def export(self, merged):
        kinds = "CSV (*.csv)" if merged else "CSV (*.csv);;JSON (*.json)"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export", "websites-with-emails.csv" if merged else "emails.csv", kinds)
        if not path:
            return
        try:
            if merged:
                save_merged(path, *self.run_source, self.results)
            else:
                save_emails(path, [self.results[s] for s in self.sites if s in self.results])
        except OSError as err:
            QMessageBox.warning(self, APP_NAME, f"The file could not be saved. Is it open in another program?\n{err}")
            return
        self.unsaved = False
        self.status.setText(f"Saved to {path}")

    def _confirm_discard(self) -> bool:
        return not self.unsaved or QMessageBox.question(
            self, APP_NAME, "These results have not been exported. Discard them?",
            QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Discard

    # ----------------------------------------------------- preferences

    def _load(self):
        for key, spin in self.spins.items():
            spin.setValue(type(spin.value())(self.store.value(key, spin.value(), type=float)))
        for key, check in self.checks.items():
            if key != "allow_bad_certs":  # always starts off
                check.setChecked(self.store.value(key, check.isChecked(), type=bool))

    def _save(self):
        for key, spin in self.spins.items():
            self.store.setValue(key, spin.value())
        for key, check in self.checks.items():
            self.store.setValue(key, check.isChecked())

    def closeEvent(self, event):
        if not self._confirm_discard():
            event.ignore()
            return
        if self.worker:
            self.worker.stop.set()
            self.worker.wait()
        self._save()
        event.accept()


def make_app() -> QApplication:
    if sys.platform == "win32":  # show our icon, not Python's, on the taskbar
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("farixdev.EmailExtractor")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
    app.setStyleSheet(STYLE.replace("ASSETS", ASSETS.as_posix()))
    return app


def main() -> int:
    app = make_app()
    store = QSettings("farixdev", "EmailExtractor")
    if not store.value("terms_accepted", False, type=bool):
        if not TermsDialog(ask=True).exec():
            return 0
        store.setValue("terms_accepted", True)
    window = MainWindow(store)
    window.show()
    return app.exec()
