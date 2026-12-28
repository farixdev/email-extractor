import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSettings

from email_extractor.core import FoundEmail, SiteResult
from email_extractor.gui import MainWindow, TermsDialog, make_app


@pytest.fixture
def window(tmp_path):
    app = make_app()
    win = MainWindow(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    win.app = app
    yield win
    win.unsaved = False
    win.close()


def fill(win, count):
    win.sites = [f"site{i}.com" for i in range(count)]
    for i, site in enumerate(win.sites):
        kind = i % 2 == 0
        win.on_result(SiteResult(site, "Found", "", 1, [
            FoundEmail(f"u{i:03}@{site}", "Page text", f"https://{site}", kind)]))


def test_pagination_search_filter_sort(window):
    fill(window, 60)
    t = window.emails
    assert (t.pages, t.table.rowCount(), t.range.text()) == (3, 25, "1\u201325 of 60")
    t.buttons[3].click()
    assert (t.page, t.table.rowCount()) == (2, 10) and not t.buttons[2].isEnabled()
    t.buttons[1].click()
    assert t.page == 1
    t.size.setCurrentText("100")
    assert (t.page, t.pages, t.table.rowCount()) == (0, 1, 60)
    t.filter.setCurrentText("Role")
    assert len(t.view) == 30
    t.search.setText("u004")
    assert [r[0] for r in t.view] == ["u004@site4.com"]
    t.search.setText("zzz")
    assert t.range.text() == "0 results" and not t.empty.isHidden()
    t.search.clear()
    t.sort_by(0)
    t.sort_by(0)
    assert t.view[0][0] == "u058@site58.com"


def test_csv_load_and_column_choice(window, tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("name,where\nA,acme.com\n", "utf-8")
    window.load_csv(path)
    assert not window.start_btn.isEnabled()
    window.column.setCurrentText("where")
    assert window.pending_sites() == ["acme.com"] and window.start_btn.isEnabled()


def test_run_finishes_and_unlocks(window):
    window.set_sites(["not a site"])
    window.toggle_run()
    worker = window.worker
    assert not window.open_btn.isEnabled()
    worker.wait(5000)
    for _ in range(5):
        window.app.processEvents()
    assert window.worker is None and window.open_btn.isEnabled()
    assert window.websites.rows[0][1] == "Failed"


def test_settings_persist(window):
    window.spins["max_pages"].setValue(20)
    window.checks["allow_bad_certs"].setChecked(True)
    window._save()
    again = MainWindow(window.store)
    assert again.settings().max_pages == 20 and not again.settings().allow_bad_certs


def test_terms_need_consent(window):
    dialog = TermsDialog(ask=True)
    from PySide6.QtWidgets import QCheckBox, QPushButton
    button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Continue")
    assert not button.isEnabled()
    dialog.findChild(QCheckBox).setChecked(True)
    assert button.isEnabled()


def test_number_boxes_show_their_values(window):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLineEdit
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.show()
    window.app.processEvents()
    for spin in window.spins.values():
        assert spin.findChild(QLineEdit).width() > 40
