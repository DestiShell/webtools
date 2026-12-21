import os
import sys

# Smooth scrolling & GPU rasterization flags (must be set before QtWebEngine import)
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--ignore-certificate-errors "
    "--ignore-ssl-errors "
    "--disable-blink-features=AutomationControlled "
    "--enable-smooth-scrolling "
    "--enable-gpu-rasterization"
)

import json
import threading
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QToolBar,
    QFileDialog, QMessageBox, QTabWidget, QMenu, QInputDialog
)
from PyQt6.QtGui import QAction, QPainter, QColor, QCursor
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineScript,
    QWebEngineSettings, QWebEngineDownloadRequest
)
from PyQt6.QtCore import QUrl, Qt, QPoint, pyqtSlot, QObject, QTimer, QDateTime
from PyQt6.QtNetwork import QNetworkProxy
from PyQt6.QtWebChannel import QWebChannel

try:
    from scripts.kits.admin_bypass import inject_xoady_cookie
except ImportError:
    inject_xoady_cookie = None

from app.paths import (
    BOOKMARKS_FILE,
    BROWSER_PROFILE_DIR,
    CRASH_LOG_FILE,
    PROJECT_ROOT,
    get_asset_path,
)
from app.api_bridge import BrowserBridgeController
from app.windows.studio import StudioWindow
from app.core.proxy_core import run_proxy_server, ProxySignals, ORIGINAL_CACHE, NETWORK_CACHE
from app.windows.emulation_win import EmulationWindow
from app.windows.intercept_win import LiveInterceptWindow
from app.windows.cookie_manager import CookieJarTracker, CookieManagerWindow
from app.windows.path_scanner import PathScannerWindow
from app.windows.mcp_win import McpManagerWindow
from app.ui.theme import get_theme
from mcp_ai.server import McpHttpDaemon, set_direct_controller

default_C, default_STYLESHEET = get_theme("theme-standard")


class CustomWebEnginePage(QWebEnginePage):
    def __init__(self, profile, parent, on_theme_changed_callback, main_window=None):
        super().__init__(profile, parent)
        self.on_theme_changed_callback = on_theme_changed_callback
        self.main_window = main_window

    def createWindow(self, _type):
        if self.main_window is not None:
            b = self.main_window.add_new_tab(QUrl("about:blank"), "Loading...")
            return b.page()
        return super().createWindow(_type)

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        if message.startswith("THEME_CHANGED:") or message.startswith("THEME_INIT:"):
            theme_name = message.split(":", 1)[1].strip()
            QTimer.singleShot(0, lambda: self.on_theme_changed_callback(theme_name))
            return
        if self.main_window is not None and hasattr(self.main_window, "ai_bridge"):
            self.main_window.ai_bridge.record_console_log(int(level.value), message, lineNumber, sourceID)


class BrowserBridge(QObject):
    def __init__(self, main_window):
        super().__init__()
        self.mw = main_window

    @pyqtSlot(str)
    def window_action(self, cmd):
        if cmd == "min":
            self.mw.showMinimized()
        elif cmd == "max":
            if self.mw.isMaximized():
                self.mw.showNormal()
            else:
                self.mw.showMaximized()
        elif cmd == "close":
            self.mw.close()

    @pyqtSlot()
    def start_drag(self):
        wh = self.mw.windowHandle()
        if wh is not None and not self.mw.isMaximized():
            wh.startSystemMove()
        self.mw.start_pos = QCursor.pos()

    @pyqtSlot(int, int)
    def do_drag(self, x, y):
        # Fallback if startSystemMove isn't active
        if getattr(self.mw, "start_pos", None) is not None:
            point = QCursor.pos()
            delta = point - self.mw.start_pos
            if not delta.isNull():
                self.mw.move(self.mw.pos() + delta)
                self.mw.start_pos = point

    @pyqtSlot(str)
    def nav_action(self, cmd):
        browser = self.mw.current_browser()
        if not browser:
            return
        if cmd == "back":
            browser.back()
        elif cmd == "forward":
            browser.forward()
        elif cmd == "reload":
            self.mw.hard_reload()

    @pyqtSlot(str)
    def go_url(self, url):
        self.mw.go(url)

    @pyqtSlot()
    def add_bookmark(self):
        self.mw.add_bookmark()

    @pyqtSlot()
    def copy_captcha(self):
        self.mw.copy_captcha_from_page()

    @pyqtSlot()
    def show_settings_menu(self):
        self.mw.settings_menu.exec(QCursor.pos())

    @pyqtSlot(str)
    def menu_action(self, action):
        if action == "tools_studio":
            self.mw.open_studio()
        elif action == "tools_network":
            self.mw.open_network_inspector()
        elif action == "tools_devtools":
            self.mw.open_devtools()
        elif action == "tools_mcp":
            self.mw.open_mcp_window()
        elif action == "action_screenshot":
            self.mw.take_screenshot()
        elif action == "action_downloads":
            self.mw.open_downloads_folder()
        elif action == "clear_data":
            self.mw.clear_all_browser_data()
        elif action == "toggle_proxy":
            self.mw.toggle_proxy()

    @pyqtSlot(int)
    def switch_tab(self, idx):
        if 0 <= idx < self.mw.tabs.count():
            self.mw.tabs.setCurrentIndex(idx)

    @pyqtSlot(int)
    def close_tab(self, idx):
        self.mw.close_tab(idx)

    @pyqtSlot()
    def new_tab(self):
        self.mw.add_new_tab()


class BrowserMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.local_dir = PROJECT_ROOT
        self.page_paused = False
        self.proxy_enabled = False
        self.tabs = None
        self._studio_log_queue = []

        self.current_theme = "theme-standard"
        self.current_theme_name = "theme-standard"
        self.current_theme_bg = default_C["bg"]
        self.current_theme_glow = QColor(139, 92, 246, 30)
        self.current_theme_glass = QColor(16, 16, 18, 230)
        self.current_theme_accent = QColor(143, 178, 255, 30)
        self.current_theme_border = QColor(255, 255, 255, 12)

        self.setWindowTitle("WebTools Browser Pro (Webtools)")
        self.resize(1240, 820)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setStyleSheet(default_STYLESHEET)

        # 1. Profile & Smooth Scrolling / GPU acceleration
        self.profile = QWebEngineProfile("MyHackerProfile", self)
        storage_dir = BROWSER_PROFILE_DIR
        os.makedirs(storage_dir, exist_ok=True)
        self.profile.setPersistentStoragePath(storage_dir)
        self.profile.setCachePath(storage_dir)
        self.profile.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        self.profile.setHttpAcceptLanguage("ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7")

        ps = self.profile.settings()
        ps.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        ps.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True)
        ps.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
        ps.setAttribute(QWebEngineSettings.WebAttribute.DnsPrefetchEnabled, True)
        ps.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)

        bypass_script = QWebEngineScript()
        bypass_script.setName("webdriver_bypass")
        bypass_script.setSourceCode("""
            try {
                delete Object.getPrototypeOf(navigator).webdriver;
                window.chrome = window.chrome || { runtime: {} };
            } catch (e) {}
        """)
        bypass_script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        bypass_script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.profile.scripts().insert(bypass_script)

        self.profile.downloadRequested.connect(self.on_download_requested)

        # 2. UI Layout (Original Top/Bottom Glass Chrome)
        central = QWidget()
        central.setObjectName("MainWindowBg")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.bridge = BrowserBridge(self)

        # Top Chrome: Titlebar + Tabs (browser_top.html)
        self.ui_view_top = QWebEngineView()
        self.ui_view_top.setFixedHeight(70)
        self.ui_view_top.page().setBackgroundColor(Qt.GlobalColor.transparent)
        self.web_channel_top = QWebChannel()
        self.web_channel_top.registerObject("backend", self.bridge)
        self.ui_view_top.page().setWebChannel(self.web_channel_top)
        self.ui_view_top.load(QUrl.fromLocalFile(self.get_ui_path("browser_top.html")))
        layout.addWidget(self.ui_view_top)

        # Center Browser Tabs
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.currentChanged.connect(self.current_tab_changed)
        layout.addWidget(self.tabs, stretch=1)

        # Bottom Chrome: Nav + Omnibox + Settings (browser_bottom.html)
        self.ui_view_bottom = QWebEngineView()
        self.ui_view_bottom.setFixedHeight(50)
        self.ui_view_bottom.page().setBackgroundColor(Qt.GlobalColor.transparent)
        self.web_channel_bottom = QWebChannel()
        self.web_channel_bottom.registerObject("backend", self.bridge)
        self.ui_view_bottom.page().setWebChannel(self.web_channel_bottom)
        self.ui_view_bottom.load(QUrl.fromLocalFile(self.get_ui_path("browser_bottom.html")))
        layout.addWidget(self.ui_view_bottom)

        self.bookmarks_bar = QToolBar()
        self.bookmarks_bar.hide()

        # 3. Auxiliary Windows (Initialized after self.tabs exists)
        self.cookie_tracker = CookieJarTracker(self.profile.cookieStore(), self)
        self.cookie_win = CookieManagerWindow(self.cookie_tracker, self.get_active_url)
        self.cookie_win.request_browser_reload.connect(self.hard_reload)

        self.proxy_signals = ProxySignals()
        self.proxy_signals.log_request.connect(self.on_log, Qt.ConnectionType.QueuedConnection)
        self.proxy_signals.intercept_hit.connect(self._on_intercept_hit, Qt.ConnectionType.QueuedConnection)
        self.proxy_signals.intercept_req_hit.connect(self._on_intercept_req_hit, Qt.ConnectionType.QueuedConnection)
        threading.Thread(target=run_proxy_server, args=(self.proxy_signals,), daemon=True).start()

        QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))

        self.hacker_win = StudioWindow()
        self.hacker_win.request_cookie_dump.connect(self.open_cookie_manager)
        self.hacker_win.request_reload.connect(self.hard_reload)
        self.hacker_win.request_full_clone.connect(self.clone_current_site)
        self.hacker_win.request_open_cookies.connect(self.open_cookie_manager)
        self.hacker_win.request_open_scanner.connect(self.open_path_scanner)

        self.intercept_win = LiveInterceptWindow()

        self.emulation_win = EmulationWindow(
            ui_path=self.get_ui_path("network_ui.html"),
            get_cookie_header_fn=self.cookie_tracker.get_cookie_header_for_url,
            is_proxy_enabled_fn=lambda: self.proxy_enabled,
        )
        self.emulation_win.open_in_studio.connect(self._open_url_in_studio)
        self.emulation_win.open_cookie_manager.connect(self.open_cookie_manager)
        self.emulation_win.open_path_scanner.connect(self.open_path_scanner)
        self.intercept_win.rules_changed.connect(self.emulation_win.bridge.refresh_all_state)

        self.scanner_win = PathScannerWindow(
            get_active_url_fn=self.get_active_url,
            get_cookie_header_fn=self.cookie_tracker.get_cookie_header_for_url,
            is_proxy_enabled_fn=lambda: self.proxy_enabled,
        )
        self.scanner_win.open_url_requested.connect(lambda u: self.add_new_tab(QUrl(u), u))

        self.devtools_win = QMainWindow()
        self.devtools_win.setWindowTitle("DevTools")
        self.devtools_view = QWebEngineView()
        self.devtools_win.setCentralWidget(self.devtools_view)
        self.devtools_win.resize(900, 650)

        self._studio_flush_timer = QTimer(self)
        self._studio_flush_timer.setInterval(150)
        self._studio_flush_timer.timeout.connect(self._flush_studio_logs)
        self._studio_flush_timer.start()

        self.ai_bridge = BrowserBridgeController(self)
        self.ai_bridge.start()
        set_direct_controller(self.ai_bridge, bridge_port=self.ai_bridge.port)

        default_mcp_port = int(os.environ.get("WEBTOOLS_MCP_PORT", "8766"))
        self.mcp_daemon = McpHttpDaemon(host="127.0.0.1", port=default_mcp_port)
        self.mcp_daemon.start(auto_fallback=True)

        self.mcp_win = McpManagerWindow(
            mcp_daemon=self.mcp_daemon,
            bridge_controller=self.ai_bridge,
            get_active_url_fn=self.get_active_url,
        )

        self._build_settings_menu()
        self.mcp_win.server_state_changed.connect(self._update_mcp_menu_label)
        self._update_mcp_menu_label()
        self.add_new_tab()

    def _build_settings_menu(self):
        self.settings_menu = QMenu(self)

        self.action_mcp = QAction("🤖 AI MCP Server (ON :8766)", self)
        self.action_mcp.triggered.connect(self.open_mcp_window)
        self.settings_menu.addAction(self.action_mcp)

        self.settings_menu.addSeparator()

        a_studio = QAction("⚡ Studio (Proxy)", self)
        a_studio.triggered.connect(self.open_studio)
        self.settings_menu.addAction(a_studio)

        a_network = QAction("📡 Network", self)
        a_network.triggered.connect(self.open_network_inspector)
        self.settings_menu.addAction(a_network)

        a_autopatch = QAction("🧩 Smart Auto-Patcher", self)
        a_autopatch.triggered.connect(self.open_auto_patcher)
        self.settings_menu.addAction(a_autopatch)

        a_cookies = QAction("🍪 Cookie Manager", self)
        a_cookies.triggered.connect(self.open_cookie_manager)
        self.settings_menu.addAction(a_cookies)

        a_paths = QAction("🔍 Site Path Scanner", self)
        a_paths.triggered.connect(self.open_path_scanner)
        self.settings_menu.addAction(a_paths)

        a_intercept_q = QAction("🎯 Live Intercept Queue", self)
        a_intercept_q.triggered.connect(lambda: (self.intercept_win.show(), self.intercept_win.raise_()))
        self.settings_menu.addAction(a_intercept_q)

        a_devtools = QAction("🔧 DevTools", self)
        a_devtools.triggered.connect(self.open_devtools)
        self.settings_menu.addAction(a_devtools)

        self.settings_menu.addSeparator()

        a_screen = QAction("📸 Screenshot", self)
        a_screen.triggered.connect(self.take_screenshot)
        self.settings_menu.addAction(a_screen)

        a_dl = QAction("📂 Downloads", self)
        a_dl.triggered.connect(self.open_downloads_folder)
        self.settings_menu.addAction(a_dl)

        a_js = QAction("💻 JS Console", self)
        a_js.triggered.connect(self.open_js_console)
        self.settings_menu.addAction(a_js)

        self.settings_menu.addSeparator()

        a_clear = QAction("🗑 Clear All Data", self)
        a_clear.triggered.connect(self.clear_all_browser_data)
        self.settings_menu.addAction(a_clear)

        self.action_proxy = QAction("🛡 PROXY: OFF", self)
        self.action_proxy.triggered.connect(self.toggle_proxy)
        self.settings_menu.addAction(self.action_proxy)

    # --- TOOL LAUNCHERS ---
    def ensure_proxy_enabled(self):
        if not self.proxy_enabled:
            self.set_proxy_state(True, reload_current=False)

    def set_proxy_state(self, enabled: bool, reload_current: bool = True):
        self.proxy_enabled = bool(enabled)
        if self.proxy_enabled:
            QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.HttpProxy, "127.0.0.1", 8085))
            self.action_proxy.setText("🛡 PROXY: ON (Активен)")
        else:
            QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
            self.action_proxy.setText("🛡 PROXY: OFF")
        if reload_current and self.current_browser():
            self.current_browser().reload()

    def toggle_proxy(self):
        self.set_proxy_state(not self.proxy_enabled, reload_current=True)

    def open_studio(self):
        self.ensure_proxy_enabled()
        self.hacker_win.show()
        self.hacker_win.raise_()
        self.hacker_win.activateWindow()

    def _open_url_in_studio(self, url: str):
        self.ensure_proxy_enabled()
        self.hacker_win.open_url_in_editor(url)

    def open_network_inspector(self):
        self.ensure_proxy_enabled()
        self.emulation_win.focus_tab("pane-inspector")

    def open_auto_patcher(self):
        self.ensure_proxy_enabled()
        self.emulation_win.focus_tab("pane-autopatch")

    def open_cookie_manager(self):
        self.cookie_win.show()
        self.cookie_win.raise_()
        self.cookie_win.activateWindow()

    def open_path_scanner(self):
        self.scanner_win.sync_from_active_tab()
        self.scanner_win.show()
        self.scanner_win.raise_()
        self.scanner_win.activateWindow()

    def open_mcp_window(self):
        self.mcp_win.refresh_ui_state()
        self.mcp_win.show()
        self.mcp_win.raise_()
        self.mcp_win.activateWindow()

    def _update_mcp_menu_label(self):
        if not hasattr(self, "action_mcp"):
            return
        if self.mcp_daemon.is_running:
            self.action_mcp.setText(f"🤖 AI MCP Server (ON :{self.mcp_daemon.port})")
        else:
            self.action_mcp.setText("🤖 AI MCP Server (OFF)")

    # --- THEME SYNC ---
    def apply_theme(self, theme_name):
        if self.current_theme == theme_name:
            return
        self.current_theme = theme_name
        self.current_theme_name = theme_name
        C, new_stylesheet = get_theme(theme_name)
        self.current_theme_bg = C["bg"]

        if theme_name == "theme-light-glass":
            self.current_theme_glow = QColor(96, 165, 250, 40)
            self.current_theme_glass = QColor(255, 255, 255, 180)
            self.current_theme_accent = QColor(96, 165, 250, 30)
            self.current_theme_border = QColor(0, 0, 0, 20)
        elif theme_name == "theme-ocean-hybrid":
            self.current_theme_glow = QColor(14, 165, 233, 40)
            self.current_theme_glass = QColor(15, 23, 42, 210)
            self.current_theme_accent = QColor(14, 165, 233, 30)
            self.current_theme_border = QColor(255, 255, 255, 20)
        elif theme_name == "theme-sunset":
            self.current_theme_glow = QColor(244, 63, 94, 40)
            self.current_theme_glass = QColor(30, 20, 30, 210)
            self.current_theme_accent = QColor(244, 63, 94, 30)
            self.current_theme_border = QColor(255, 255, 255, 20)
        else:
            self.current_theme_glow = QColor(143, 178, 255, 40)
            self.current_theme_glass = QColor(16, 16, 18, 230)
            self.current_theme_accent = QColor(143, 178, 255, 30)
            self.current_theme_border = QColor(255, 255, 255, 12)

        self.setStyleSheet(new_stylesheet)

        g = self.current_theme_glass
        a = self.current_theme_accent
        color_js = (
            f"applyThemeVars('{self.current_theme_bg}', "
            f"'rgba({g.red()}, {g.green()}, {g.blue()}, 0.7)', null, "
            f"'rgba({a.red()}, {a.green()}, {a.blue()}, 1)', "
            f"'rgba({a.red()}, {a.green()}, {a.blue()}, 0.3)');"
        )
        self.ui_view_top.page().runJavaScript(color_js)
        self.ui_view_bottom.page().runJavaScript(color_js)
        self.update()

    def paintEvent(self, event):
        if hasattr(self, "current_theme_bg"):
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor(self.current_theme_bg))
        super().paintEvent(event)

    # --- TABS & NAVIGATION ---
    def get_active_url(self) -> str:
        b = self.current_browser()
        return b.url().toString() if b else ""

    def current_browser(self):
        if getattr(self, "tabs", None) is not None and self.tabs.count() > 0:
            return self.tabs.currentWidget()
        return None

    def add_new_tab(self, qurl=None, label="Новая вкладка"):
        if qurl is None:
            if self.tabs.count() == 0:
                qurl = QUrl.fromLocalFile(self.get_ui_path("splash.html"))
            else:
                qurl = QUrl.fromLocalFile(self.get_ui_path("home.html"))

        browser = QWebEngineView()
        page = CustomWebEnginePage(self.profile, browser, self.apply_theme, self)
        s = page.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)
        browser.setPage(page)
        page.setDevToolsPage(self.devtools_view.page())
        browser.setUrl(qurl)

        i = self.tabs.addTab(browser, label)
        self.tabs.setCurrentIndex(i)

        browser.urlChanged.connect(lambda q, b=browser: self.update_urlbar(q, b))
        browser.loadFinished.connect(lambda _, b=browser: self.update_tab_title(b))
        return browser

    def update_tab_title(self, browser):
        i = self.tabs.indexOf(browser)
        if i != -1:
            title = browser.page().title() or "Без имени"
            self.tabs.setTabText(i, title[:20] + "..." if len(title) > 20 else title)
            self.sync_tabs_to_ui()

    def sync_tabs_to_ui(self):
        tabs_data = []
        for i in range(self.tabs.count()):
            browser = self.tabs.widget(i)
            tabs_data.append({"title": self.tabs.tabText(i), "url": browser.url().toString()})
        json_str = json.dumps(tabs_data).replace("\\", "\\\\").replace("'", "\\'")
        self.ui_view_top.page().runJavaScript(f"syncTabs('{json_str}', {self.tabs.currentIndex()});")

    def current_tab_changed(self, i):
        browser = self.current_browser()
        if browser:
            self.update_urlbar(browser.url(), browser)
            browser.page().setDevToolsPage(self.devtools_view.page())
        self.sync_tabs_to_ui()

    def update_urlbar(self, q, browser=None):
        if browser is not None and browser is not self.current_browser():
            return
        url_str = q.toString().replace("\\", "\\\\").replace("'", "\\'")
        self.ui_view_bottom.page().runJavaScript(f"updateUrlBar('{url_str}');")

    def close_tab(self, i):
        if self.tabs.count() < 2:
            return
        browser = self.tabs.widget(i)
        self.tabs.removeTab(i)
        if browser:
            browser.deleteLater()
        self.sync_tabs_to_ui()

    def go(self, u=None):
        if not u:
            return
        u = u.strip()
        if not u:
            return
        if "." not in u and not u.startswith(("http://", "https://", "file://", "localhost")):
            u = "https://duckduckgo.com/?q=" + u
        elif not u.startswith(("http://", "https://", "file://")):
            if u.startswith(("localhost", "127.0.0.1", "0.0.0.0")):
                u = "http://" + u
            else:
                u = "https://" + u
        browser = self.current_browser()
        if browser:
            browser.setUrl(QUrl(u))

    def hard_reload(self):
        browser = self.current_browser()
        if not browser:
            return
        self.profile.clearHttpCache()
        browser.triggerPageAction(QWebEnginePage.WebAction.ReloadAndBypassCache)

    # --- PROXY LOGS & NON-INTRUSIVE INTERCEPT ---
    def on_log(
        self,
        fid,
        m,
        u,
        s,
        c,
        req_headers_json="{}",
        req_body="",
        resp_headers_json="{}",
        resp_body="",
        tags_json="[]",
    ):
        try:
            req_headers = json.loads(req_headers_json) if req_headers_json else {}
        except Exception:
            req_headers = {}
        try:
            resp_headers = json.loads(resp_headers_json) if resp_headers_json else {}
        except Exception:
            resp_headers = {}
        try:
            tags = json.loads(tags_json) if tags_json else []
        except Exception:
            tags = []

        self._studio_log_queue.append((u, m, c))
        self.emulation_win.add_network_log(
            fid, m, u, s, c, req_headers, req_body, resp_headers, resp_body, tags
        )

    def _flush_studio_logs(self):
        if not self._studio_log_queue:
            return
        batch = self._studio_log_queue[:40]
        del self._studio_log_queue[:40]
        for u, m, c in batch:
            self.hacker_win.add_log(u, m, c)

    def _on_intercept_hit(self, fid, method, url, status_code, headers_json, body, ctype):
        self.intercept_win.enqueue_response(fid, method, url, status_code, headers_json, body, ctype)

    def _on_intercept_req_hit(self, fid, method, url, headers_json, body, ctype):
        self.intercept_win.enqueue_request(fid, method, url, headers_json, body, ctype)

    # --- EXTRAS ---
    def on_download_requested(self, download):
        try:
            is_page_save = download.isSavePageDownload()
        except Exception:
            is_page_save = False
        if is_page_save:
            download.cancel()
            QTimer.singleShot(0, self.clone_current_site)
            return
        suggested = download.downloadFileName()
        dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить файл", os.path.join(dl_dir, suggested))
        if path:
            download.setDownloadDirectory(os.path.dirname(path))
            download.setDownloadFileName(os.path.basename(path))
            download.accept()
        else:
            download.cancel()

    def open_downloads_folder(self):
        dl_path = os.path.join(os.path.expanduser("~"), "Downloads")
        if os.path.exists(dl_path):
            os.startfile(dl_path)

    def clone_current_site(self):
        browser = self.current_browser()
        if not browser:
            return
        url = browser.url()
        host = url.host() if url.isValid() and url.host() else "website"
        default_path = os.path.join(os.path.expanduser("~"), "Downloads", f"{host}_clone.html")
        path, _ = QFileDialog.getSaveFileName(self, "Клонировать сайт (Полностью)", default_path, "Webpage Complete (*.html)")
        if not path:
            return
        ans = QMessageBox.question(
            self, "Save page",
            "Сохранить со скриптами (живая копия: WebGL, шейдеры, анимации)?\n\nДа - скрипты работают как на сайте.\nНет - статичный снимок DOM без скриптов.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
        )
        if ans == QMessageBox.StandardButton.Cancel:
            return
        from app.site_saver import SiteSaver
        self._site_saver = SiteSaver(browser.page(), path, live=(ans == QMessageBox.StandardButton.Yes), parent=self)
        old_title = self.windowTitle()
        self.setWindowTitle("Сохранение страницы...")

        def _done(msg):
            self.setWindowTitle(old_title)
            QMessageBox.information(self, "Save page", msg)
        self._site_saver.finished.connect(_done)
        self._site_saver.start()

    def add_bookmark(self):
        browser = self.current_browser()
        if not browser:
            return
        data = []
        if os.path.exists(BOOKMARKS_FILE):
            try:
                with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                pass
        title = browser.title() or browser.url().toString()
        data.append({"title": title, "url": browser.url().toString()})
        with open(BOOKMARKS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

    def open_devtools(self):
        self.devtools_win.show()
        browser = self.current_browser()
        if browser:
            browser.page().triggerAction(QWebEnginePage.WebAction.InspectElement)

    def open_js_console(self):
        browser = self.current_browser()
        if not browser:
            return
        code, ok = QInputDialog.getMultiLineText(self, "JS Console", "JavaScript:", "document.cookie")
        if ok and code.strip():
            browser.page().runJavaScript(
                code.strip(),
                0,
                lambda res: QMessageBox.information(self, "JS Result", str(res)[:500]) if res is not None else None,
            )

    def copy_captcha_from_page(self):
        browser = self.current_browser()
        if not browser:
            return
        js = """
        (function() {
            var selectors = [
                'textarea[name="g-recaptcha-response"]', 'input[name="g-recaptcha-response"]',
                'textarea[name="h-captcha-response"]', 'input[name="h-captcha-response"]',
                'textarea[name="cf-turnstile-response"]', 'input[name="cf-turnstile-response"]',
                'input[name="smart-token"]', 'textarea[name="smart-token"]'
            ];
            for (var s of selectors) {
                var el = document.querySelector(s);
                if (el && el.value) return el.value;
            }
            var el2 = document.querySelector('[data-hcaptcha-response]');
            return (el2 && el2.getAttribute('data-hcaptcha-response')) || "";
        })();
        """
        browser.page().runJavaScript(
            js,
            lambda tok: (
                QApplication.clipboard().setText(str(tok)),
                QMessageBox.information(self, "Captcha", "Токен скопирован в буфер обмена."),
            ) if tok else QMessageBox.information(self, "Captcha", "Токен не найден."),
        )

    def take_screenshot(self):
        browser = self.current_browser()
        if not browser:
            return
        ts = QDateTime.currentDateTime().toString("yyyyMMdd_HHmmss")
        dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить скриншот", os.path.join(dl_dir, f"screenshot_{ts}.png"), "Images (*.png)")
        if path:
            browser.grab().save(path, "PNG")

    def clear_all_browser_data(self):
        ans = QMessageBox.question(
            self, "Clear All Data", "Удалить все куки, кеш и данные сайтов?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.cookie_tracker.clear_all()
            self.profile.clearHttpCache()
            self.profile.clearAllVisitedLinks()
            browser = self.current_browser()
            if browser:
                browser.page().runJavaScript("try { localStorage.clear(); sessionStorage.clear(); } catch(e) {}")
                browser.reload()

    def get_ui_path(self, f_name):
        return get_asset_path(f_name)

    def closeEvent(self, e):
        if hasattr(self, "mcp_daemon"):
            self.mcp_daemon.stop()
        if hasattr(self, "ai_bridge"):
            self.ai_bridge.stop()
        self.intercept_win.forward_all()
        for win in (self.hacker_win, self.emulation_win, self.cookie_win, self.scanner_win, self.devtools_win, self.intercept_win, getattr(self, "mcp_win", None)):
            if win is not None:
                try:
                    win.close()
                except Exception:
                    pass
        e.accept()


def run_app():
    import traceback

    def crash_handler(exc_type, exc_value, exc_tb):
        crash_info = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        print(f"UNHANDLED EXCEPTION:\n{crash_info}")
        try:
            with open(CRASH_LOG_FILE, "w", encoding="utf-8") as f:
                f.write(crash_info)
        except Exception:
            pass

    sys.excepthook = crash_handler

    app = QApplication(sys.argv)
    w = BrowserMainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    run_app()
