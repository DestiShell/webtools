import concurrent.futures
import json
import os
import re
import threading
import uuid
from urllib.parse import urljoin, urlparse

import requests
import urllib3
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QSpinBox, QCheckBox, QProgressBar, QTableWidget,
    QTableWidgetItem, QHeaderView, QFrame, QFileDialog, QApplication,
    QAbstractItemView
)

from app.paths import DIRSEARCH_DICC_FILE
from app.core.proxy_core import ORIGINAL_CACHE, NETWORK_CACHE

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


PRESET_ADMIN_AUTH = [
    "admin", "admin/", "admin/login", "admin/dashboard", "administrator", "panel",
    "dashboard", "cp", "controlpanel", "manage", "management", "moderator", "staff",
    "internal", "console", "debug", "debug/pprof", "login", "signin", "signup",
    "register", "auth", "auth/login", "auth/me", "auth/session", "auth/refresh",
    "oauth/token", "sso", "account", "profile", "settings", "users", "user",
    "superadmin", "root", "backend", "cms", "portal",
]

PRESET_API_DOCS = [
    "api", "api/v1", "api/v2", "api/v3", "api/me", "api/user", "api/users",
    "api/admin", "api/admin/users", "api/admin/keys", "api/admin/config",
    "api/auth", "api/auth/login", "api/auth/me", "api/auth/register",
    "api/config", "api/settings", "api/status", "api/health", "api/version",
    "api/debug", "api/tokens", "api/keys", "api/upload", "api/files",
    "graphql", "api/graphql", "graphiql", "playground",
    "swagger", "swagger-ui", "swagger-ui.html", "swagger.json", "api-docs",
    "v2/api-docs", "v3/api-docs", "openapi.json", "docs", "redoc",
    "health", "healthz", "readyz", "status", "metrics", "info", "version",
    "actuator", "actuator/health", "actuator/env", "actuator/mappings",
]

PRESET_SENSITIVE_CONFIGS = [
    "robots.txt", "sitemap.xml", "security.txt", ".well-known/security.txt",
    ".well-known/openid-configuration", "crossdomain.xml", "manifest.json",
    "package.json", "composer.json", "tsconfig.json", "webpack.config.js",
    ".env", ".env.local", ".env.production", ".env.backup", ".env.example",
    ".git/HEAD", ".git/config", ".gitignore", ".svn/entries", ".DS_Store",
    "config.json", "config.js", "config.php", "config.yml", "settings.json",
    "local.settings.json", "appsettings.json", "web.config", "phpinfo.php",
    "info.php", "server-status", "server-info", "nginx.conf", "Dockerfile",
    "docker-compose.yml", "backup.zip", "backup.sql", "dump.sql", "db.sql",
    "database.sqlite", "storage/logs/laravel.log", "debug.log", "error.log",
    "trace.axd", "_next/data", "asset-manifest.json", "sourcemaps",
]


SCANNER_QSS = """
QMainWindow, QWidget#ScannerRoot {
    background-color: #0c0e12;
    color: #e4e4e7;
    font-family: 'Inter', 'Segoe UI', sans-serif;
    font-size: 12px;
}
QFrame#TopBar, QFrame#ConfigBar, QFrame#BottomBar {
    background-color: #12151c;
    border-bottom: 1px solid #232834;
}
QFrame#BottomBar {
    border-bottom: none;
    border-top: 1px solid #232834;
}
QLineEdit, QComboBox, QSpinBox {
    background-color: #161a23;
    border: 1px solid #272d3b;
    border-radius: 4px;
    padding: 5px 8px;
    color: #e4e4e7;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #3b82f6;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QComboBox QAbstractItemView {
    background-color: #161a23;
    border: 1px solid #272d3b;
    color: #e4e4e7;
    selection-background-color: #2563eb;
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
QPushButton {
    background-color: #191e28;
    border: 1px solid #2a3140;
    border-radius: 4px;
    padding: 5px 12px;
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
QPushButton#StopBtn {
    background-color: rgba(239, 68, 68, 0.14);
    border: 1px solid rgba(239, 68, 68, 0.4);
    color: #f87171;
    font-weight: 600;
}
QProgressBar {
    background-color: #161a23;
    border: 1px solid #272d3b;
    border-radius: 3px;
    text-align: center;
    color: #d4d8e2;
    font-size: 10px;
    max-height: 16px;
}
QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 2px;
}
QCheckBox {
    color: #b4bccf;
    spacing: 6px;
}
"""


# Regex for passive extraction of routes from JS bundles, HTML links, fetch/axios calls
PASSIVE_PATH_REGEX = re.compile(
    r"""(?:"|'|`)(\/[a-zA-Z0-9_\-\.\/]{1,110}(?:\?[a-zA-Z0-9_\-=&]{1,60})?)(?:"|'|`)"""
)


def extract_passive_paths(base_url: str) -> list:
    parsed_base = urlparse(base_url)
    target_host = (parsed_base.hostname or "").lower()
    origin = f"{parsed_base.scheme or 'https'}://{parsed_base.netloc}" if parsed_base.netloc else ""

    seen = set()
    results = []

    skip_prefixes = ("//", "/_next/static/css", "/_next/static/media")
    skip_exts = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".woff", ".woff2", ".ttf", ".ico", ".css")

    combined = {}
    combined.update(NETWORK_CACHE)
    combined.update(ORIGINAL_CACHE)

    for res_url, content in list(combined.items()):
        p = urlparse(res_url)
        if target_host and (p.hostname or "").lower() != target_host:
            continue

        # Also record the captured URL path itself
        if p.path and p.path != "/" and not p.path.lower().endswith(skip_exts):
            if p.path not in seen:
                seen.add(p.path)
                results.append({
                    "status": "CAPTURED",
                    "source": "TRAFFIC",
                    "path": p.path + (f"?{p.query}" if p.query else ""),
                    "url": res_url,
                    "ctype": "captured-flow",
                    "size": len(content or ""),
                    "info": "Observed in browser traffic",
                })

        if not content or len(content) > 3_000_000:
            continue

        for m in PASSIVE_PATH_REGEX.finditer(content):
            candidate = m.group(1).strip()
            if not candidate.startswith("/") or candidate.startswith(skip_prefixes):
                continue
            if len(candidate) < 2 or " " in candidate or "\n" in candidate:
                continue
            clean_no_q = candidate.split("?", 1)[0].lower()
            if clean_no_q.endswith(skip_exts):
                continue
            # Filter noisy JS regex fragments like /a/g or /i
            if len(clean_no_q) <= 3 and clean_no_q not in ("/me", "/db", "/ui", "/cp", "/v1", "/v2"):
                continue
            if candidate not in seen:
                seen.add(candidate)
                full_u = urljoin(origin + "/", candidate.lstrip("/")) if origin else candidate
                results.append({
                    "status": "FOUND-JS",
                    "source": "PASSIVE",
                    "path": candidate,
                    "url": full_u,
                    "ctype": "source-ref",
                    "size": 0,
                    "info": f"Extracted from {p.path.split('/')[-1] or 'document'}",
                })

    return results


class ActiveScanWorker(QThread):
    batch_found = pyqtSignal(list)
    progress_changed = pyqtSignal(int, int)
    scan_finished = pyqtSignal(str)

    def __init__(
        self,
        base_url: str,
        paths: list,
        allowed_statuses: set,
        threads: int = 15,
        timeout: float = 5.0,
        cookie_header: str = "",
        use_proxy: bool = False,
        filter_soft404: bool = True,
    ):
        super().__init__()
        self.base_url = base_url.rstrip("/") + "/"
        self.paths = paths
        self.allowed_statuses = allowed_statuses
        self.threads = max(1, min(40, threads))
        self.timeout = timeout
        self.cookie_header = cookie_header
        self.use_proxy = use_proxy
        self.filter_soft404 = filter_soft404
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def _make_session(self) -> requests.Session:
        s = requests.Session()
        s.verify = False
        s.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/json,application/xhtml+xml,*/*;q=0.8",
            "X-WebTools-Internal": "1",
        })
        if self.cookie_header:
            s.headers["Cookie"] = self.cookie_header
        if self.use_proxy:
            s.proxies = {"http": "http://127.0.0.1:8085", "https": "http://127.0.0.1:8085"}
        return s

    def run(self):
        total = len(self.paths)
        if total == 0:
            self.scan_finished.emit("No paths to scan.")
            return

        # Calibrate Soft-404 baseline (for SPAs returning 200 index.html on all unknown paths)
        soft404_len = None
        soft404_ctype = ""
        soft404_redirect = None
        if self.filter_soft404 and not self._stop_event.is_set():
            try:
                cal_session = self._make_session()
                probe_url = urljoin(self.base_url, f"wt-nonexistent-{uuid.uuid4().hex[:10]}")
                r = cal_session.get(probe_url, timeout=self.timeout, allow_redirects=False)
                if r.status_code == 200:
                    soft404_len = len(r.content or b"")
                    soft404_ctype = (r.headers.get("Content-Type", "") or "").split(";")[0].strip().lower()
                elif r.status_code in (301, 302, 307, 308):
                    soft404_redirect = r.headers.get("Location", "")
            except Exception:
                pass

        local_tls = threading.local()

        def _get_thread_session():
            if not hasattr(local_tls, "session"):
                local_tls.session = self._make_session()
            return local_tls.session

        def _probe_one(rel_path: str):
            if self._stop_event.is_set():
                return None
            clean_rel = rel_path.lstrip("/")
            full_url = urljoin(self.base_url, clean_rel)
            try:
                sess = _get_thread_session()
                resp = sess.get(full_url, timeout=self.timeout, allow_redirects=False)
                code = resp.status_code
                if code not in self.allowed_statuses:
                    return None

                body_len = len(resp.content or b"")
                ctype = (resp.headers.get("Content-Type", "") or "").split(";")[0].strip()
                location = resp.headers.get("Location", "")

                # Filter SPA catch-all Soft-404
                if soft404_len is not None and code == 200:
                    if ctype.lower() == soft404_ctype and abs(body_len - soft404_len) <= 28:
                        return None
                if soft404_redirect and code in (301, 302, 307, 308) and location == soft404_redirect:
                    return None

                return {
                    "status": str(code),
                    "source": "ACTIVE",
                    "path": "/" + clean_rel,
                    "url": full_url,
                    "ctype": ctype or "—",
                    "size": body_len,
                    "info": f"-> {location}" if location else "",
                }
            except Exception:
                return None

        completed = 0
        pending_batch = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.threads) as pool:
            futures = [pool.submit(_probe_one, p) for p in self.paths]
            for fut in concurrent.futures.as_completed(futures):
                if self._stop_event.is_set():
                    break
                completed += 1
                res = fut.result()
                if res:
                    pending_batch.append(res)
                if len(pending_batch) >= 8 or completed % 15 == 0 or completed == total:
                    if pending_batch:
                        self.batch_found.emit(pending_batch)
                        pending_batch = []
                    self.progress_changed.emit(completed, total)

        if pending_batch:
            self.batch_found.emit(pending_batch)

        if self._stop_event.is_set():
            self.scan_finished.emit(f"Stopped ({completed}/{total} checked)")
        else:
            self.scan_finished.emit(f"Completed ({total} paths probed)")


class PathScannerWindow(QMainWindow):
    open_url_requested = pyqtSignal(str)
    send_to_composer_requested = pyqtSignal(str, str)

    def __init__(self, get_active_url_fn=None, get_cookie_header_fn=None, is_proxy_enabled_fn=None):
        super().__init__()
        self.get_active_url_fn = get_active_url_fn
        self.get_cookie_header_fn = get_cookie_header_fn
        self.is_proxy_enabled_fn = is_proxy_enabled_fn
        self.worker = None
        self.custom_wordlist_path = None
        self._seen_urls = set()

        self.setWindowTitle("WebTools — Site Path & Endpoint Discovery")
        self.resize(1120, 700)
        self.setStyleSheet(SCANNER_QSS)

        root = QWidget()
        root.setObjectName("ScannerRoot")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Row 1: Target Bar
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        t_layout = QHBoxLayout(top_bar)
        t_layout.setContentsMargins(12, 8, 12, 8)
        t_layout.setSpacing(8)

        t_layout.addWidget(QLabel("Target Origin:"))
        self.inp_target = QLineEdit()
        self.inp_target.setPlaceholderText("https://example.com")
        t_layout.addWidget(self.inp_target, 1)

        btn_sync_tab = QPushButton("Use Active Tab")
        btn_sync_tab.clicked.connect(self.sync_from_active_tab)
        t_layout.addWidget(btn_sync_tab)

        self.btn_passive = QPushButton("Extract JS/HTML Endpoints")
        self.btn_passive.clicked.connect(self.run_passive_extract)
        t_layout.addWidget(self.btn_passive)

        self.btn_start = QPushButton("Start Active Scan")
        self.btn_start.setObjectName("PrimaryBtn")
        self.btn_start.clicked.connect(self.toggle_active_scan)
        t_layout.addWidget(self.btn_start)

        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self.clear_results)
        t_layout.addWidget(btn_clear)

        layout.addWidget(top_bar)

        # Row 2: Config Bar
        cfg_bar = QFrame()
        cfg_bar.setObjectName("ConfigBar")
        c_layout = QHBoxLayout(cfg_bar)
        c_layout.setContentsMargins(12, 7, 12, 7)
        c_layout.setSpacing(10)

        c_layout.addWidget(QLabel("Wordlist:"))
        self.cmb_preset = QComboBox()
        self.cmb_preset.addItems([
            "Combined Quick Audit (~165 paths)",
            "Admin & Auth Panels",
            "API / GraphQL / Swagger",
            "Sensitive Files & Configs",
            "Dirsearch dicc.txt (first 1500)",
            "Dirsearch dicc.txt (full)",
            "Custom Wordlist File...",
        ])
        self.cmb_preset.currentIndexChanged.connect(self._on_preset_changed)
        c_layout.addWidget(self.cmb_preset)

        c_layout.addWidget(QLabel("Extensions:"))
        self.inp_exts = QLineEdit()
        self.inp_exts.setPlaceholderText(".json,.php,.bak (optional)")
        self.inp_exts.setMaximumWidth(145)
        c_layout.addWidget(self.inp_exts)

        c_layout.addWidget(QLabel("Status:"))
        self.inp_status = QLineEdit("200,201,204,301,302,307,401,403,405,500")
        self.inp_status.setMaximumWidth(220)
        c_layout.addWidget(self.inp_status)

        c_layout.addWidget(QLabel("Threads:"))
        self.spin_threads = QSpinBox()
        self.spin_threads.setRange(1, 40)
        self.spin_threads.setValue(18)
        c_layout.addWidget(self.spin_threads)

        self.chk_cookies = QCheckBox("Include Cookies")
        self.chk_cookies.setChecked(True)
        c_layout.addWidget(self.chk_cookies)

        self.chk_soft404 = QCheckBox("Filter Soft-404")
        self.chk_soft404.setChecked(True)
        c_layout.addWidget(self.chk_soft404)

        self.inp_filter = QLineEdit()
        self.inp_filter.setPlaceholderText("Filter results...")
        self.inp_filter.setMaximumWidth(150)
        self.inp_filter.textChanged.connect(self._apply_table_filter)
        c_layout.addWidget(self.inp_filter)

        layout.addWidget(cfg_bar)

        # Results Table
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Status", "Source", "Path", "Content-Type", "Size", "Notes / Redirect"])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(3, 170)
        self.table.setColumnWidth(5, 220)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        layout.addWidget(self.table, 1)

        # Bottom Status & Action Bar
        bot_bar = QFrame()
        bot_bar.setObjectName("BottomBar")
        b_layout = QHBoxLayout(bot_bar)
        b_layout.setContentsMargins(12, 7, 12, 7)
        b_layout.setSpacing(10)

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setStyleSheet("color: #8b93a6;")
        b_layout.addWidget(self.lbl_status)

        self.progress = QProgressBar()
        self.progress.setFixedWidth(220)
        self.progress.setValue(0)
        b_layout.addWidget(self.progress)

        b_layout.addStretch()

        btn_copy = QPushButton("Copy Selected URL")
        btn_copy.clicked.connect(self.copy_selected_url)
        b_layout.addWidget(btn_copy)

        btn_open = QPushButton("Open in Browser Tab")
        btn_open.setObjectName("PrimaryBtn")
        btn_open.clicked.connect(self.open_selected_in_browser)
        b_layout.addWidget(btn_open)

        btn_export = QPushButton("Export JSON")
        btn_export.clicked.connect(self.export_results)
        b_layout.addWidget(btn_export)

        layout.addWidget(bot_bar)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.inp_target.text().strip():
            self.sync_from_active_tab()

    def sync_from_active_tab(self):
        if callable(self.get_active_url_fn):
            url = self.get_active_url_fn() or ""
            if url.startswith(("http://", "https://")):
                p = urlparse(url)
                self.inp_target.setText(f"{p.scheme}://{p.netloc}")

    def _on_preset_changed(self, idx: int):
        if idx == 6:
            path, _ = QFileDialog.getOpenFileName(self, "Select Wordlist (.txt)", "", "Text Files (*.txt);;All Files (*)")
            if path:
                self.custom_wordlist_path = path
                self.lbl_status.setText(f"Loaded custom list: {os.path.basename(path)}")

    def _build_wordlist(self) -> list:
        idx = self.cmb_preset.currentIndex()
        raw = []
        if idx == 0:
            raw = PRESET_ADMIN_AUTH + PRESET_API_DOCS + PRESET_SENSITIVE_CONFIGS
        elif idx == 1:
            raw = list(PRESET_ADMIN_AUTH)
        elif idx == 2:
            raw = list(PRESET_API_DOCS)
        elif idx == 3:
            raw = list(PRESET_SENSITIVE_CONFIGS)
        elif idx in (4, 5):
            dicc_path = DIRSEARCH_DICC_FILE
            if os.path.exists(dicc_path):
                with open(dicc_path, "r", encoding="utf-8", errors="ignore") as f:
                    lines = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
                raw = lines[:1500] if idx == 4 else lines
            else:
                raw = PRESET_ADMIN_AUTH + PRESET_API_DOCS + PRESET_SENSITIVE_CONFIGS
        elif idx == 6 and self.custom_wordlist_path and os.path.exists(self.custom_wordlist_path):
            with open(self.custom_wordlist_path, "r", encoding="utf-8", errors="ignore") as f:
                raw = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]

        exts = [e.strip() for e in self.inp_exts.text().split(",") if e.strip()]
        expanded = []
        seen = set()
        for item in raw:
            if "%EXT%" in item:
                rep_exts = exts if exts else ["php", "json", "html"]
                for ext in rep_exts:
                    cand = item.replace("%EXT%", ext.lstrip("."))
                    if cand not in seen:
                        seen.add(cand)
                        expanded.append(cand)
            else:
                if item not in seen:
                    seen.add(item)
                    expanded.append(item)
                for ext in exts:
                    e_clean = "." + ext.lstrip(".")
                    if "." not in item.split("/")[-1]:
                        cand = item + e_clean
                        if cand not in seen:
                            seen.add(cand)
                            expanded.append(cand)
        return expanded

    def run_passive_extract(self):
        target = self.inp_target.text().strip()
        if not target:
            self.sync_from_active_tab()
            target = self.inp_target.text().strip()
        items = extract_passive_paths(target)
        self._append_rows(items)
        self.lbl_status.setText(f"Passive extraction found {len(items)} routes/endpoints in cached traffic.")

    def toggle_active_scan(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.btn_start.setText("Stopping...")
            return

        target = self.inp_target.text().strip()
        if not target:
            self.sync_from_active_tab()
            target = self.inp_target.text().strip()
        if not target.startswith(("http://", "https://")):
            if target:
                target = "https://" + target
                self.inp_target.setText(target)
            else:
                self.lbl_status.setText("Enter a valid https:// target URL first.")
                return

        statuses = set()
        for part in self.inp_status.text().split(","):
            part = part.strip()
            if part.isdigit():
                statuses.add(int(part))
        if not statuses:
            statuses = {200, 201, 204, 301, 302, 401, 403, 405, 500}

        wordlist = self._build_wordlist()
        cookie_hdr = ""
        if self.chk_cookies.isChecked() and callable(self.get_cookie_header_fn):
            cookie_hdr = self.get_cookie_header_fn(target) or ""

        use_proxy = bool(self.is_proxy_enabled_fn()) if callable(self.is_proxy_enabled_fn) else False

        self.progress.setMaximum(max(1, len(wordlist)))
        self.progress.setValue(0)
        self.btn_start.setText("Stop Scan")
        self.btn_start.setObjectName("StopBtn")
        self.btn_start.style().unpolish(self.btn_start)
        self.btn_start.style().polish(self.btn_start)
        self.lbl_status.setText(f"Scanning {len(wordlist)} paths on {target}...")

        self.worker = ActiveScanWorker(
            base_url=target,
            paths=wordlist,
            allowed_statuses=statuses,
            threads=self.spin_threads.value(),
            cookie_header=cookie_hdr,
            use_proxy=use_proxy,
            filter_soft404=self.chk_soft404.isChecked(),
        )
        self.worker.batch_found.connect(self._append_rows)
        self.worker.progress_changed.connect(self._on_progress)
        self.worker.scan_finished.connect(self._on_finished)
        self.worker.start()

    def _on_progress(self, done: int, total: int):
        self.progress.setMaximum(max(1, total))
        self.progress.setValue(done)
        self.lbl_status.setText(f"Probing {done}/{total} paths — {self.table.rowCount()} discovered")

    def _on_finished(self, msg: str):
        self.btn_start.setText("Start Active Scan")
        self.btn_start.setObjectName("PrimaryBtn")
        self.btn_start.style().unpolish(self.btn_start)
        self.btn_start.style().polish(self.btn_start)
        self.lbl_status.setText(f"{msg} — {self.table.rowCount()} total results")

    def _append_rows(self, items: list):
        filt = self.inp_filter.text().strip().lower()
        for entry in items:
            key = (entry["source"], entry["url"])
            if key in self._seen_urls:
                continue
            self._seen_urls.add(key)

            row = self.table.rowCount()
            self.table.insertRow(row)

            st = str(entry["status"])
            st_item = QTableWidgetItem(st)
            if st.startswith("2") or st == "CAPTURED":
                st_item.setForeground(QColor("#10b981"))
            elif st.startswith("3"):
                st_item.setForeground(QColor("#60a5fa"))
            elif st in ("401", "403", "405"):
                st_item.setForeground(QColor("#f59e0b"))
            elif st.startswith("5"):
                st_item.setForeground(QColor("#ef4444"))
            else:
                st_item.setForeground(QColor("#a855f7"))

            size_val = entry.get("size", 0)
            size_str = f"{size_val} B" if size_val else "—"
            if size_val >= 1024:
                size_str = f"{size_val / 1024:.1f} KB"

            cols = [
                st_item,
                QTableWidgetItem(entry["source"]),
                QTableWidgetItem(entry["path"]),
                QTableWidgetItem(entry.get("ctype", "—")),
                QTableWidgetItem(size_str),
                QTableWidgetItem(entry.get("info", "")),
            ]
            for c_idx, cell in enumerate(cols):
                cell.setData(Qt.ItemDataRole.UserRole, entry["url"])
                self.table.setItem(row, c_idx, cell)

            if filt and filt not in f"{st} {entry['path']} {entry.get('ctype', '')}".lower():
                self.table.setRowHidden(row, True)

    def _apply_table_filter(self, txt: str):
        f = txt.strip().lower()
        for r in range(self.table.rowCount()):
            st = self.table.item(r, 0).text() if self.table.item(r, 0) else ""
            pth = self.table.item(r, 2).text() if self.table.item(r, 2) else ""
            ct = self.table.item(r, 3).text() if self.table.item(r, 3) else ""
            hide = bool(f and f not in f"{st} {pth} {ct}".lower())
            self.table.setRowHidden(r, hide)

    def clear_results(self):
        self._seen_urls.clear()
        self.table.setRowCount(0)
        self.progress.setValue(0)
        self.lbl_status.setText("Cleared")

    def _selected_url(self) -> str:
        sel = self.table.selectedItems()
        if not sel:
            return ""
        return sel[0].data(Qt.ItemDataRole.UserRole) or ""

    def _on_row_double_clicked(self, row: int, _col: int):
        it = self.table.item(row, 0)
        if it:
            url = it.data(Qt.ItemDataRole.UserRole)
            if url:
                self.open_url_requested.emit(url)

    def open_selected_in_browser(self):
        u = self._selected_url()
        if u:
            self.open_url_requested.emit(u)

    def copy_selected_url(self):
        u = self._selected_url()
        if u:
            QApplication.clipboard().setText(u)

    def export_results(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Discovered Paths", "paths_report.json", "JSON (*.json)")
        if not path:
            return
        rows = []
        for r in range(self.table.rowCount()):
            rows.append({
                "status": self.table.item(r, 0).text(),
                "source": self.table.item(r, 1).text(),
                "path": self.table.item(r, 2).text(),
                "url": self.table.item(r, 0).data(Qt.ItemDataRole.UserRole),
                "content_type": self.table.item(r, 3).text(),
                "size": self.table.item(r, 4).text(),
                "notes": self.table.item(r, 5).text(),
            })
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)
