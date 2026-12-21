import base64
import json
from urllib.parse import urlparse

from PyQt6.QtCore import Qt, QObject, QDateTime, pyqtSignal, QUrl
from PyQt6.QtGui import QColor
from PyQt6.QtNetwork import QNetworkCookie
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QPlainTextEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QCheckBox, QSplitter, QFrame, QFileDialog, QMessageBox, QInputDialog,
    QTabWidget, QSpinBox, QApplication, QAbstractItemView
)

from app.core.proxy_core import COOKIE_RULES, save_persisted_rules


MANAGER_QSS = """
QMainWindow, QWidget#CookieRoot {
    background-color: #0c0e12;
    color: #e4e4e7;
    font-family: 'Inter', 'Segoe UI', sans-serif;
    font-size: 12px;
}
QFrame#TopToolbar, QFrame#EditorCard {
    background-color: #12151c;
    border-bottom: 1px solid #232834;
}
QFrame#CardBox {
    background-color: #12151c;
    border: 1px solid #232834;
    border-radius: 6px;
}
QTableWidget {
    background-color: #0e1015;
    alternate-background-color: #11141b;
    border: none;
    gridline-color: #1c202b;
    color: #d4d8e2;
    selection-background-color: rgba(59, 130, 246, 0.2);
    selection-color: #ffffff;
    font-family: 'JetBrains Mono', 'Consolas', monospace;
    font-size: 11px;
}
QHeaderView::section {
    background-color: #141821;
    color: #8b93a6;
    border: none;
    border-bottom: 1px solid #232834;
    border-right: 1px solid #1c202b;
    padding: 6px 8px;
    font-family: 'Inter', 'Segoe UI', sans-serif;
    font-size: 11px;
    font-weight: 600;
}
QLineEdit, QPlainTextEdit, QSpinBox {
    background-color: #161a23;
    border: 1px solid #272d3b;
    border-radius: 4px;
    padding: 5px 8px;
    color: #e4e4e7;
    font-size: 12px;
}
QPlainTextEdit {
    font-family: 'JetBrains Mono', 'Consolas', monospace;
    font-size: 11px;
}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {
    border: 1px solid #3b82f6;
}
QPushButton {
    background-color: #191e28;
    border: 1px solid #2a3140;
    border-radius: 4px;
    padding: 5px 11px;
    color: #d4d8e2;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #232a38;
    border-color: #3a4459;
    color: #ffffff;
}
QPushButton#PrimaryBtn {
    background-color: #2563eb;
    border: 1px solid #3b82f6;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background-color: #3b82f6;
}
QPushButton#DangerBtn {
    background-color: rgba(239, 68, 68, 0.12);
    border: 1px solid rgba(239, 68, 68, 0.35);
    color: #f87171;
}
QPushButton#DangerBtn:hover {
    background-color: rgba(239, 68, 68, 0.22);
    color: #fca5a5;
}
QTabWidget::pane {
    border: none;
    background: #0c0e12;
}
QTabBar::tab {
    background: #10131a;
    color: #8b93a6;
    padding: 8px 16px;
    border-bottom: 2px solid transparent;
    font-weight: 600;
    font-size: 12px;
}
QTabBar::tab:hover {
    color: #e4e4e7;
}
QTabBar::tab:selected {
    color: #3b82f6;
    border-bottom: 2px solid #3b82f6;
    background: #141821;
}
QCheckBox {
    color: #b4bccf;
    spacing: 6px;
}
"""


def _decode_bytes_safe(qbytearray) -> str:
    try:
        return bytes(qbytearray).decode("utf-8")
    except Exception:
        return bytes(qbytearray).decode("latin1", errors="replace")


def _try_decode_jwt(val: str) -> str:
    if not val or val.count(".") != 2:
        return ""
    parts = val.strip().split(".")
    if not parts[0].startswith("eyJ"):
        return ""
    decoded_parts = []
    for idx, p in enumerate(parts[:2]):
        padded = p + "=" * (-len(p) % 4)
        try:
            raw = base64.urlsafe_b64decode(padded.encode("ascii"))
            obj = json.loads(raw.decode("utf-8"))
            label = "HEADER" if idx == 0 else "PAYLOAD"
            decoded_parts.append(f"// JWT {label}\n" + json.dumps(obj, indent=2, ensure_ascii=False))
        except Exception:
            return ""
    return "\n\n".join(decoded_parts)


class CookieJarTracker(QObject):
    """
    Continuously tracks QWebEngineCookieStore in real time without timers or duplicate listeners.
    """
    cookies_changed = pyqtSignal()

    def __init__(self, cookie_store, parent=None):
        super().__init__(parent)
        self.store = cookie_store
        # key: (domain, path, name) -> dict
        self.cookies = {}
        self.store.cookieAdded.connect(self._on_cookie_added)
        self.store.cookieRemoved.connect(self._on_cookie_removed)
        self.store.loadAllCookies()

    @staticmethod
    def _make_key(cookie: QNetworkCookie):
        domain = cookie.domain() or ""
        path = cookie.path() or "/"
        name = _decode_bytes_safe(cookie.name())
        return (domain, path, name)

    def _on_cookie_added(self, cookie: QNetworkCookie):
        key = self._make_key(cookie)
        exp = cookie.expirationDate()
        self.cookies[key] = {
            "name": key[2],
            "value": _decode_bytes_safe(cookie.value()),
            "domain": key[0],
            "path": key[1],
            "secure": cookie.isSecure(),
            "httpOnly": cookie.isHttpOnly(),
            "session": cookie.isSessionCookie(),
            "expiration": exp.toString(Qt.DateFormat.ISODate) if exp.isValid() else "",
            "qt_cookie": QNetworkCookie(cookie),
        }
        self.cookies_changed.emit()

    def _on_cookie_removed(self, cookie: QNetworkCookie):
        key = self._make_key(cookie)
        if key in self.cookies:
            del self.cookies[key]
            self.cookies_changed.emit()

    def all_items(self) -> list:
        return sorted(self.cookies.values(), key=lambda x: (x["domain"].lstrip("."), x["name"]))

    def domain_matches(self, cookie_domain: str, host: str) -> bool:
        if not host:
            return True
        cd = (cookie_domain or "").lstrip(".").lower()
        h = host.lstrip(".").lower()
        return h == cd or h.endswith("." + cd) or cd.endswith("." + h)

    def get_cookie_header_for_url(self, url: str) -> str:
        parsed = urlparse(url)
        host = parsed.hostname or ""
        if not host:
            return ""
        pairs = []
        for item in self.all_items():
            if self.domain_matches(item["domain"], host):
                pairs.append(f"{item['name']}={item['value']}")
        return "; ".join(pairs)

    def upsert_cookie(
        self,
        name: str,
        value: str,
        domain: str,
        path: str = "/",
        secure: bool = False,
        http_only: bool = False,
        session: bool = False,
        days_ttl: int = 30,
        old_key=None,
    ):
        if old_key and old_key in self.cookies:
            old_item = self.cookies.get(old_key)
            if old_item and (old_key != (domain, path, name)):
                self.delete_by_key(old_key)

        c = QNetworkCookie(name.encode("utf-8"), value.encode("utf-8"))
        clean_domain = domain.strip()
        c.setDomain(clean_domain)
        c.setPath(path.strip() or "/")
        c.setSecure(bool(secure))
        c.setHttpOnly(bool(http_only))
        if not session and days_ttl > 0:
            c.setExpirationDate(QDateTime.currentDateTimeUtc().addDays(int(days_ttl)))

        scheme = "https" if secure or not clean_domain.startswith(("localhost", "127.0.0.1")) else "http"
        origin_host = clean_domain.lstrip(".")
        origin = QUrl(f"{scheme}://{origin_host}{path if path.startswith('/') else '/' + path}")
        self.store.setCookie(c, origin)

    def delete_by_key(self, key):
        item = self.cookies.get(key)
        if not item:
            return
        qt_c = item.get("qt_cookie")
        if qt_c is not None:
            self.store.deleteCookie(qt_c)

    def delete_for_host(self, host: str):
        for key, item in list(self.cookies.items()):
            if self.domain_matches(item["domain"], host):
                self.delete_by_key(key)

    def clear_all(self):
        self.store.deleteAllCookies()
        self.cookies.clear()
        self.cookies_changed.emit()


class CookieManagerWindow(QMainWindow):
    request_browser_reload = pyqtSignal()

    def __init__(self, tracker: CookieJarTracker, get_active_url_fn=None):
        super().__init__()
        self.tracker = tracker
        self.get_active_url_fn = get_active_url_fn
        self._selected_key = None

        self.setWindowTitle("WebTools — Cookie & Session Manager")
        self.resize(1100, 700)
        self.setStyleSheet(MANAGER_QSS)

        root = QWidget()
        root.setObjectName("CookieRoot")
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.tabs = QTabWidget()
        root_layout.addWidget(self.tabs)

        # TAB 1: Live Browser Cookie Jar
        jar_tab = QWidget()
        jar_layout = QVBoxLayout(jar_tab)
        jar_layout.setContentsMargins(0, 0, 0, 0)
        jar_layout.setSpacing(0)

        toolbar = QFrame()
        toolbar.setObjectName("TopToolbar")
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(12, 8, 12, 8)
        tb_layout.setSpacing(8)

        self.inp_filter = QLineEdit()
        self.inp_filter.setPlaceholderText("Filter cookies by domain, name, or value...")
        self.inp_filter.textChanged.connect(self.refresh_table)
        tb_layout.addWidget(self.inp_filter, 1)

        self.chk_current_site = QCheckBox("Active Tab Domain Only")
        self.chk_current_site.toggled.connect(self.refresh_table)
        tb_layout.addWidget(self.chk_current_site)

        btn_new = QPushButton("+ New Cookie")
        btn_new.setObjectName("PrimaryBtn")
        btn_new.clicked.connect(self.prepare_new_cookie)
        tb_layout.addWidget(btn_new)

        btn_copy_hdr = QPushButton("Copy Cookie Header")
        btn_copy_hdr.clicked.connect(self.copy_site_cookie_header)
        tb_layout.addWidget(btn_copy_hdr)

        btn_paste_hdr = QPushButton("Inject Raw Header")
        btn_paste_hdr.clicked.connect(self.paste_raw_cookie_header)
        tb_layout.addWidget(btn_paste_hdr)

        btn_import = QPushButton("Import JSON")
        btn_import.clicked.connect(self.import_json)
        tb_layout.addWidget(btn_import)

        btn_export = QPushButton("Export JSON")
        btn_export.clicked.connect(self.export_json)
        tb_layout.addWidget(btn_export)

        btn_del_site = QPushButton("Clear Site")
        btn_del_site.setObjectName("DangerBtn")
        btn_del_site.clicked.connect(self.clear_current_site_cookies)
        tb_layout.addWidget(btn_del_site)

        btn_del_all = QPushButton("Clear All")
        btn_del_all.setObjectName("DangerBtn")
        btn_del_all.clicked.connect(self.clear_all_cookies)
        tb_layout.addWidget(btn_del_all)

        jar_layout.addWidget(toolbar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(1)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Domain", "Name", "Value", "Path", "Flags", "Expires"])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(0, 190)
        self.table.setColumnWidth(1, 170)
        self.table.setColumnWidth(5, 170)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        splitter.addWidget(self.table)

        # Bottom Editor Inspector
        editor_frame = QFrame()
        editor_frame.setObjectName("EditorCard")
        ed_layout = QVBoxLayout(editor_frame)
        ed_layout.setContentsMargins(14, 10, 14, 12)
        ed_layout.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setSpacing(8)

        row1.addWidget(QLabel("Name:"))
        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("session_id")
        row1.addWidget(self.ed_name, 2)

        row1.addWidget(QLabel("Domain:"))
        self.ed_domain = QLineEdit()
        self.ed_domain.setPlaceholderText(".example.com")
        row1.addWidget(self.ed_domain, 2)

        row1.addWidget(QLabel("Path:"))
        self.ed_path = QLineEdit("/")
        self.ed_path.setMaximumWidth(110)
        row1.addWidget(self.ed_path)

        row1.addWidget(QLabel("TTL (days):"))
        self.ed_ttl = QSpinBox()
        self.ed_ttl.setRange(1, 3650)
        self.ed_ttl.setValue(30)
        row1.addWidget(self.ed_ttl)

        self.ed_secure = QCheckBox("Secure")
        self.ed_httponly = QCheckBox("HttpOnly")
        self.ed_session = QCheckBox("Session")
        row1.addWidget(self.ed_secure)
        row1.addWidget(self.ed_httponly)
        row1.addWidget(self.ed_session)

        ed_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(10)

        val_col = QVBoxLayout()
        val_col.addWidget(QLabel("Cookie Value:"))
        self.ed_value = QPlainTextEdit()
        self.ed_value.setPlaceholderText("Cookie value...")
        self.ed_value.setMaximumHeight(110)
        self.ed_value.textChanged.connect(self._update_jwt_preview)
        val_col.addWidget(self.ed_value)
        row2.addLayout(val_col, 3)

        jwt_col = QVBoxLayout()
        jwt_col.addWidget(QLabel("Decoded JWT Inspector (auto):"))
        self.jwt_preview = QPlainTextEdit()
        self.jwt_preview.setReadOnly(True)
        self.jwt_preview.setPlaceholderText("If value is a JWT token, decoded header & claims appear here.")
        self.jwt_preview.setMaximumHeight(110)
        jwt_col.addWidget(self.jwt_preview)
        row2.addLayout(jwt_col, 2)

        ed_layout.addLayout(row2)

        act_row = QHBoxLayout()
        self.lbl_count = QLabel("0 cookies")
        self.lbl_count.setStyleSheet("color: #8b93a6;")
        act_row.addWidget(self.lbl_count)
        act_row.addStretch()

        btn_delete_sel = QPushButton("Delete Selected")
        btn_delete_sel.setObjectName("DangerBtn")
        btn_delete_sel.clicked.connect(self.delete_selected_cookie)
        act_row.addWidget(btn_delete_sel)

        btn_save_reload = QPushButton("Save & Reload Tab")
        btn_save_reload.clicked.connect(lambda: self.save_cookie_edit(reload_tab=True))
        act_row.addWidget(btn_save_reload)

        btn_save = QPushButton("Save Cookie")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(lambda: self.save_cookie_edit(reload_tab=False))
        act_row.addWidget(btn_save)

        ed_layout.addLayout(act_row)
        splitter.addWidget(editor_frame)
        splitter.setSizes([430, 230])

        jar_layout.addWidget(splitter, 1)
        self.tabs.addTab(jar_tab, "Browser Cookie Jar")

        # TAB 2: Proxy Wire Cookie Rules
        wire_tab = QWidget()
        w_layout = QVBoxLayout(wire_tab)
        w_layout.setContentsMargins(16, 16, 16, 16)
        w_layout.setSpacing(14)

        flags_card = QFrame()
        flags_card.setObjectName("CardBox")
        fc_layout = QHBoxLayout(flags_card)
        fc_layout.setContentsMargins(14, 12, 14, 12)
        fc_layout.setSpacing(18)

        fc_layout.addWidget(QLabel("Response Set-Cookie Attribute Stripping (Proxy Mode):"))
        self.chk_strip_httponly = QCheckBox("Strip HttpOnly (expose to document.cookie)")
        self.chk_strip_secure = QCheckBox("Strip Secure")
        self.chk_strip_samesite = QCheckBox("Strip SameSite")
        self.chk_strip_httponly.setChecked(bool(COOKIE_RULES.get("strip_httponly")))
        self.chk_strip_secure.setChecked(bool(COOKIE_RULES.get("strip_secure")))
        self.chk_strip_samesite.setChecked(bool(COOKIE_RULES.get("strip_samesite")))
        for chk in (self.chk_strip_httponly, self.chk_strip_secure, self.chk_strip_samesite):
            chk.toggled.connect(self._save_wire_flags)
            fc_layout.addWidget(chk)
        fc_layout.addStretch()
        w_layout.addWidget(flags_card)

        add_card = QFrame()
        add_card.setObjectName("CardBox")
        ac_layout = QVBoxLayout(add_card)
        ac_layout.setContentsMargins(14, 12, 14, 12)
        ac_layout.setSpacing(10)

        r_url = QHBoxLayout()
        r_url.addWidget(QLabel("URL Cookie Override:"))
        self.inp_wire_url = QLineEdit()
        self.inp_wire_url.setPlaceholderText("URL pattern (e.g. */api/* or example.com)")
        r_url.addWidget(self.inp_wire_url, 1)
        self.inp_wire_val = QLineEdit()
        self.inp_wire_val.setPlaceholderText("role=admin; auth_token=...")
        r_url.addWidget(self.inp_wire_val, 2)
        btn_add_wire_url = QPushButton("Add URL Rule")
        btn_add_wire_url.setObjectName("PrimaryBtn")
        btn_add_wire_url.clicked.connect(self._add_wire_url_rule)
        r_url.addWidget(btn_add_wire_url)
        ac_layout.addLayout(r_url)

        r_rep = QHBoxLayout()
        r_rep.addWidget(QLabel("Header String Replace:"))
        self.inp_wire_search = QLineEdit()
        self.inp_wire_search.setPlaceholderText("Search in Cookie header (e.g. role=user)")
        r_rep.addWidget(self.inp_wire_search, 1)
        self.inp_wire_replace = QLineEdit()
        self.inp_wire_replace.setPlaceholderText("Replace with (e.g. role=admin)")
        r_rep.addWidget(self.inp_wire_replace, 2)
        btn_add_wire_rep = QPushButton("Add Replace Rule")
        btn_add_wire_rep.setObjectName("PrimaryBtn")
        btn_add_wire_rep.clicked.connect(self._add_wire_replace_rule)
        r_rep.addWidget(btn_add_wire_rep)
        ac_layout.addLayout(r_rep)

        w_layout.addWidget(add_card)

        self.wire_table = QTableWidget(0, 4)
        self.wire_table.setHorizontalHeaderLabels(["Rule Type", "Match / Search", "Replacement / Cookie", "Action"])
        self.wire_table.verticalHeader().setVisible(False)
        self.wire_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.wire_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.wire_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.wire_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        w_layout.addWidget(self.wire_table, 1)

        self.tabs.addTab(wire_tab, "Proxy Wire Overrides")

        self.tracker.cookies_changed.connect(self.refresh_table)
        self.refresh_table()
        self.refresh_wire_table()

    def _active_host(self) -> str:
        if callable(self.get_active_url_fn):
            u = self.get_active_url_fn() or ""
            p = urlparse(u)
            return p.hostname or ""
        return ""

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_table()
        self.refresh_wire_table()

    def refresh_table(self):
        filt = self.inp_filter.text().strip().lower()
        host_only = self.chk_current_site.isChecked()
        active_host = self._active_host()

        items = []
        for c in self.tracker.all_items():
            if host_only and active_host and not self.tracker.domain_matches(c["domain"], active_host):
                continue
            if filt:
                hay = f"{c['domain']} {c['name']} {c['value']}".lower()
                if filt not in hay:
                    continue
            items.append(c)

        self.table.setRowCount(len(items))
        for row, c in enumerate(items):
            key = (c["domain"], c["path"], c["name"])
            flags = []
            if c["httpOnly"]:
                flags.append("HttpOnly")
            if c["secure"]:
                flags.append("Secure")
            if c["session"]:
                flags.append("Session")

            vals = [
                c["domain"],
                c["name"],
                c["value"][:140] + ("..." if len(c["value"]) > 140 else ""),
                c["path"],
                ", ".join(flags) if flags else "—",
                "Session" if c["session"] else (c["expiration"] or "—"),
            ]
            for col, text in enumerate(vals):
                it = QTableWidgetItem(text)
                it.setData(Qt.ItemDataRole.UserRole, key)
                if col == 1:
                    it.setForeground(QColor("#60a5fa"))
                self.table.setItem(row, col, it)

        self.lbl_count.setText(f"{len(items)} cookies shown ({len(self.tracker.cookies)} total in jar)")

    def _on_row_selected(self):
        sel = self.table.selectedItems()
        if not sel:
            return
        key = sel[0].data(Qt.ItemDataRole.UserRole)
        c = self.tracker.cookies.get(key)
        if not c:
            return
        self._selected_key = key
        self.ed_name.setText(c["name"])
        self.ed_domain.setText(c["domain"])
        self.ed_path.setText(c["path"])
        self.ed_secure.setChecked(c["secure"])
        self.ed_httponly.setChecked(c["httpOnly"])
        self.ed_session.setChecked(c["session"])
        self.ed_value.setPlainText(c["value"])

    def _update_jwt_preview(self):
        val = self.ed_value.toPlainText().strip()
        self.jwt_preview.setPlainText(_try_decode_jwt(val))

    def prepare_new_cookie(self):
        self._selected_key = None
        self.table.clearSelection()
        host = self._active_host() or "example.com"
        self.ed_name.setText("")
        self.ed_domain.setText(host)
        self.ed_path.setText("/")
        self.ed_secure.setChecked(True)
        self.ed_httponly.setChecked(False)
        self.ed_session.setChecked(False)
        self.ed_value.setPlainText("")
        self.ed_name.setFocus()

    def save_cookie_edit(self, reload_tab: bool = False):
        name = self.ed_name.text().strip()
        domain = self.ed_domain.text().strip()
        path = self.ed_path.text().strip() or "/"
        value = self.ed_value.toPlainText()
        if not name or not domain:
            QMessageBox.warning(self, "Cookie Manager", "Cookie Name and Domain are required.")
            return

        self.tracker.upsert_cookie(
            name=name,
            value=value,
            domain=domain,
            path=path,
            secure=self.ed_secure.isChecked(),
            http_only=self.ed_httponly.isChecked(),
            session=self.ed_session.isChecked(),
            days_ttl=self.ed_ttl.value(),
            old_key=self._selected_key,
        )
        self._selected_key = (domain, path, name)
        if reload_tab:
            self.request_browser_reload.emit()

    def delete_selected_cookie(self):
        if not self._selected_key:
            return
        self.tracker.delete_by_key(self._selected_key)
        self._selected_key = None

    def copy_site_cookie_header(self):
        url = self.get_active_url_fn() if callable(self.get_active_url_fn) else ""
        hdr = self.tracker.get_cookie_header_for_url(url)
        if not hdr:
            QMessageBox.information(self, "Cookie Header", "No cookies matched the active tab domain.")
            return
        QApplication.clipboard().setText(hdr)
        QMessageBox.information(self, "Cookie Header", "Copied Cookie header to clipboard.")

    def paste_raw_cookie_header(self):
        host = self._active_host() or "example.com"
        raw, ok = QInputDialog.getMultiLineText(
            self,
            "Inject Raw Cookie Header",
            f"Target domain: {host}\nPaste 'Cookie: key=val; key2=val2' or 'key=val; key2=val2':",
            "",
        )
        if not ok or not raw.strip():
            return
        text = raw.strip()
        if text.lower().startswith("cookie:"):
            text = text.split(":", 1)[1].strip()
        injected = 0
        for part in text.split(";"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                self.tracker.upsert_cookie(k.strip(), v.strip(), host, "/", secure=True)
                injected += 1
        QMessageBox.information(self, "Cookie Manager", f"Injected {injected} cookies into {host}.")

    def export_json(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Cookies JSON", "cookies_export.json", "JSON (*.json)")
        if not path:
            return
        out = []
        for c in self.tracker.all_items():
            out.append({
                "name": c["name"],
                "value": c["value"],
                "domain": c["domain"],
                "path": c["path"],
                "secure": c["secure"],
                "httpOnly": c["httpOnly"],
                "session": c["session"],
                "expirationDate": c["expiration"],
            })
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        QMessageBox.information(self, "Export Cookies", f"Saved {len(out)} cookies to {path}")

    def import_json(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Cookies JSON", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                raise ValueError("Expected JSON list of cookie objects.")
            count = 0
            for item in data:
                if not isinstance(item, dict) or not item.get("name") or not item.get("domain"):
                    continue
                self.tracker.upsert_cookie(
                    name=str(item["name"]),
                    value=str(item.get("value", "")),
                    domain=str(item["domain"]),
                    path=str(item.get("path", "/")),
                    secure=bool(item.get("secure", False)),
                    http_only=bool(item.get("httpOnly", False)),
                    session=bool(item.get("session", False)),
                )
                count += 1
            QMessageBox.information(self, "Import Cookies", f"Imported {count} cookies.")
        except Exception as e:
            QMessageBox.critical(self, "Import Error", str(e))

    def clear_current_site_cookies(self):
        host = self._active_host()
        if not host:
            return
        self.tracker.delete_for_host(host)

    def clear_all_cookies(self):
        ans = QMessageBox.question(
            self, "Clear All Cookies", "Delete all cookies across all domains?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.tracker.clear_all()

    # --- Wire Rules Tab ---
    def _save_wire_flags(self):
        COOKIE_RULES["strip_httponly"] = self.chk_strip_httponly.isChecked()
        COOKIE_RULES["strip_secure"] = self.chk_strip_secure.isChecked()
        COOKIE_RULES["strip_samesite"] = self.chk_strip_samesite.isChecked()
        save_persisted_rules()

    def _add_wire_url_rule(self):
        u = self.inp_wire_url.text().strip()
        v = self.inp_wire_val.text().strip()
        if not u or not v:
            return
        COOKIE_RULES["url_rules"][u] = v
        save_persisted_rules()
        self.inp_wire_url.clear()
        self.inp_wire_val.clear()
        self.refresh_wire_table()

    def _add_wire_replace_rule(self):
        s = self.inp_wire_search.text().strip()
        r = self.inp_wire_replace.text().strip()
        if not s:
            return
        COOKIE_RULES["replace_rules"].append({"search": s, "replace": r})
        save_persisted_rules()
        self.inp_wire_search.clear()
        self.inp_wire_replace.clear()
        self.refresh_wire_table()

    def refresh_wire_table(self):
        rows = []
        for u, val in COOKIE_RULES.get("url_rules", {}).items():
            rows.append(("URL Override", u, val, ("url", u)))
        for idx, r in enumerate(COOKIE_RULES.get("replace_rules", [])):
            rows.append(("Replace", r.get("search", ""), r.get("replace", ""), ("rep", idx)))

        self.wire_table.setRowCount(len(rows))
        for i, (rtype, col1, col2, meta) in enumerate(rows):
            self.wire_table.setItem(i, 0, QTableWidgetItem(rtype))
            self.wire_table.setItem(i, 1, QTableWidgetItem(col1))
            self.wire_table.setItem(i, 2, QTableWidgetItem(col2))
            btn_rm = QPushButton("Remove")
            btn_rm.setObjectName("DangerBtn")
            btn_rm.clicked.connect(lambda _, m=meta: self._remove_wire_rule(m))
            self.wire_table.setCellWidget(i, 3, btn_rm)

    def _remove_wire_rule(self, meta):
        kind, key = meta
        if kind == "url":
            COOKIE_RULES["url_rules"].pop(key, None)
        elif kind == "rep":
            rules = COOKIE_RULES.get("replace_rules", [])
            if 0 <= key < len(rules):
                rules.pop(key)
        save_persisted_rules()
        self.refresh_wire_table()
