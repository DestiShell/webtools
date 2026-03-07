import sys
import os
import json
import threading
from PyQt6.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QToolBar,
                             QLineEdit, QPushButton, QFileDialog, QMessageBox, QTabWidget, QTabBar, QLabel, QMenu)
try:
    from admin_bypass import inject_xoady_cookie
except ImportError as _e:
    print(f"[WARN] admin_bypass unavailable ({_e}), admin features disabled")
    inject_xoady_cookie = None
from PyQt6.QtGui import QAction, QPainter, QColor, QRadialGradient, QBrush, QPen
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineDownloadRequest
from PyQt6.QtCore import QUrl, Qt, QPoint
from PyQt6.QtNetwork import QNetworkProxy, QNetworkCookie

from studio import StudioWindow
from proxy_core import run_proxy_server, ProxySignals, NETWORK_CACHE
from emulation_win import EmulationWindow
from theme import get_theme

# Получим дефолтную тему для глобального применения до запуска окна
default_C, default_STYLESHEET = get_theme('theme-standard')

# Adding specific flags for bypass and usability
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--ignore-certificate-errors --ignore-ssl-errors --disable-blink-features=AutomationControlled --disable-features=IsolateOrigins,site-per-process"

BOOKMARKS_FILE = "bookmarks.json"

class CustomWebEnginePage(QWebEnginePage):
    def __init__(self, profile, parent, on_theme_changed_callback):
        super().__init__(profile, parent)
        self.on_theme_changed_callback = on_theme_changed_callback

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        if message.startswith("THEME_CHANGED:") or message.startswith("THEME_INIT:"):
            theme_name = message.split(":")[1].strip()
            # MUST execute on the Main GUI Thread! V8 callback thread doing setStyleSheet crashes with 0xC0000409
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, lambda: self.on_theme_changed_callback(theme_name))
        # super().javaScriptConsoleMessage(level, message, lineNumber, sourceID)

class CustomTitleBar(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.main_window = parent
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(10, 0, 0, 0)
        self.layout.setSpacing(0)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.title_label = QLabel("Sekynda Browser Pro (Webtools)")
        self.title_label.setObjectName("TitleLabel")
        self.layout.addWidget(self.title_label)
        
        self.layout.addStretch()
        
        self.btn_min = QPushButton("—")
        self.btn_min.setObjectName("WindowBtn")
        self.btn_min.clicked.connect(self.main_window.showMinimized)
        
        self.btn_max = QPushButton("☐")
        self.btn_max.setObjectName("WindowBtn")
        self.btn_max.clicked.connect(self.toggle_max)
        
        self.btn_close = QPushButton("✕")
        self.btn_close.setObjectName("WindowCloseBtn")
        self.btn_close.clicked.connect(self.main_window.close)
        
        self.layout.addWidget(self.btn_min)
        self.layout.addWidget(self.btn_max)
        self.layout.addWidget(self.btn_close)
        
        self.start_pos = None

    def toggle_max(self):
        if self.main_window.isMaximized():
            self.main_window.showNormal()
        else:
            self.main_window.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if self.start_pos is not None:
            delta = event.globalPosition().toPoint() - self.start_pos
            self.main_window.move(self.main_window.pos() + delta)
            self.start_pos = event.globalPosition().toPoint()

    def mouseReleaseEvent(self, event):
        self.start_pos = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Основной фон зависит от темы
        theme_bg = getattr(self.main_window, "current_theme_bg", "#09090b")
        theme_glow = getattr(self.main_window, "current_theme_glow", QColor(139, 92, 246, 25))
        
        painter.fillRect(self.rect(), QColor(theme_bg))
        
        # Свечение слева
        w, h = self.width(), self.height()
        grad = QRadialGradient(0, 0, w/2)
        if isinstance(theme_glow, str): theme_glow = QColor(theme_glow)
        grad.setColorAt(0, theme_glow)
        grad.setColorAt(1, QColor(0,0,0,0))
        painter.fillRect(self.rect(), grad)
        
        border_c = getattr(self.main_window, "current_theme_border", QColor(255, 255, 255, 12))
        painter.setPen(border_c if isinstance(border_c, QColor) else QColor(border_c))
        painter.drawLine(0, h-1, w, h-1)

class GlassToolBar(QToolBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        mw = self.window()
            
        glass_bg = getattr(mw, "current_theme_glass", QColor(5, 5, 8, 230))
        accent = getattr(mw, "current_theme_accent", QColor(59, 130, 246, 20))
        border_c = getattr(mw, "current_theme_border", QColor(255, 255, 255, 12))
        
        # Легкий стеклянный эффект
        painter.fillRect(self.rect(), glass_bg if isinstance(glass_bg, QColor) else QColor(glass_bg))
        
        w, h = self.width(), self.height()
        
        # Свечение по центру
        grad = QRadialGradient(w/2, h, w/2)
        grad.setColorAt(0, accent if isinstance(accent, QColor) else QColor(accent)) 
        grad.setColorAt(1, QColor(0,0,0,0))
        painter.fillRect(self.rect(), grad)
        
        # Тонкая линия сверху
        painter.setPen(border_c if isinstance(border_c, QColor) else QColor(border_c))
        painter.drawLine(0, 0, w, 0)
        
        # Обязательно рисуем содержимое (кнопки и тд)
        super().paintEvent(event)

class BrowserMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_theme = 'theme-standard'
        self.current_theme_bg = default_C['bg']
        self.current_theme_glow = QColor(139, 92, 246, 30)
        self.current_theme_glass = QColor(5, 5, 8, 230)
        self.current_theme_accent = QColor(59, 130, 246, 30)
        self.current_theme_border = QColor(255, 255, 255, 12)
        
        self.setWindowTitle("Sekynda Browser Pro (Webtools)")
        self.resize(1200, 800)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet(default_STYLESHEET)

        # 1. ОБХОД CLOUDFLARE, НАСТРОЙКА ПРОФИЛЯ
        self.profile = QWebEngineProfile("MyHackerProfile", self)
        self.profile.setPersistentStoragePath(os.path.abspath("./browser_data"))
        self.profile.setCachePath(os.path.abspath("./browser_data"))

        # Инъекция продвинутого скрипта для обхода Cloudflare
        bypass_script = QWebEngineScript()
        bypass_script.setName("webdriver_bypass")
        bypass_script.setSourceCode("""
            delete Object.getPrototypeOf(navigator).webdriver;
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['ru-RU', 'ru', 'en-US', 'en'] });
            window.chrome = { runtime: {} };
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
            );
        """)
        bypass_script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        bypass_script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.profile.scripts().insert(bypass_script)

        # Обработка скачиваний (Downloads)
        self.profile.downloadRequested.connect(self.on_download_requested)

        # Запуск прокси
        self.proxy_signals = ProxySignals()
        self.proxy_signals.log_request.connect(self.on_log, Qt.ConnectionType.QueuedConnection)
        self.proxy_signals.intercept_hit.connect(self._on_intercept_hit, Qt.ConnectionType.QueuedConnection)
        threading.Thread(target=run_proxy_server, args=(self.proxy_signals,), daemon=True).start()
        
        # Прокси выключен по умолчанию для прохождения Cloudflare!
        self.proxy_enabled = False
        QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))

        # Окна
        self.hacker_win = StudioWindow()
        self.hacker_win.request_cookie_dump.connect(self.dump_all_cookies)
        self.hacker_win.request_reload.connect(self.hard_reload)
        self.hacker_win.request_full_clone.connect(self.clone_current_site)

        self.emulation_win = EmulationWindow()

        self.devtools_win = QMainWindow()
        self.devtools_win.setWindowTitle("DevTools")
        self.devtools_view = QWebEngineView()
        self.devtools_win.setCentralWidget(self.devtools_view)
        self.devtools_win.resize(800, 600)

        # UI Главного окна
        central = QWidget()
        central.setObjectName("MainWindowBg")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 1. Custom Title Bar
        self.title_bar = CustomTitleBar(self)
        self.title_bar.setFixedHeight(30)
        self.title_bar.setObjectName("TitleBar")
        layout.addWidget(self.title_bar)

        # 2. Вкладки (Tabs)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.current_tab_changed)
        layout.addWidget(self.tabs, stretch=1)

        # Навигация закладок (спрятана по умолчанию)
        self.bookmarks_bar = QToolBar()
        self.bookmarks_bar.setObjectName("BookmarksBar")
        self.bookmarks_bar.setMovable(False)
        self.bookmarks_bar.hide()
        layout.addWidget(self.bookmarks_bar)
        self.load_bookmarks()

         # Тулбар с навигацией (Снизу!)
        tb = GlassToolBar()
        tb.setObjectName("BrowserToolBar")
        tb.setMovable(False)
        layout.addWidget(tb)

        # Кнопки навигации
        btn_back = QPushButton("←")
        btn_back.setObjectName("NavBtn")
        btn_back.setToolTip("Назад")
        btn_back.clicked.connect(lambda: self.current_browser().back() if self.current_browser() else None)
        tb.addWidget(btn_back)

        btn_forward = QPushButton("→")
        btn_forward.setObjectName("NavBtn")
        btn_forward.setToolTip("Вперед")
        btn_forward.clicked.connect(lambda: self.current_browser().forward() if self.current_browser() else None)
        tb.addWidget(btn_forward)

        btn_reload = QPushButton("↻")
        btn_reload.setObjectName("NavBtn")
        btn_reload.clicked.connect(self.hard_reload)
        btn_reload.setToolTip("Обновить / Очистить кэш")
        tb.addWidget(btn_reload)

        # ⏸ Pause / ▶ Resume
        self.page_paused = False
        self.btn_pause = QPushButton("⏸")
        self.btn_pause.setObjectName("NavBtn")
        self.btn_pause.setToolTip("Заморозить / Разморозить страницу")
        self.btn_pause.clicked.connect(self.toggle_page_freeze)
        tb.addWidget(self.btn_pause)

        btn_star = QPushButton("★")
        btn_star.setObjectName("NavBtn")
        btn_star.clicked.connect(self.add_bookmark)
        tb.addWidget(btn_star)

        # Адресная строка
        self.url_bar = QLineEdit()
        self.url_bar.setObjectName("UrlBar")
        self.url_bar.setPlaceholderText("Введите запрос или URL...")
        self.url_bar.returnPressed.connect(self.go)
        tb.addWidget(self.url_bar)

        btn_go = QPushButton("GO")
        btn_go.setObjectName("ActionBtn")
        btn_go.clicked.connect(self.go)
        tb.addWidget(btn_go)
        
        btn_new_tab = QPushButton("+")
        btn_new_tab.setObjectName("ActionBtn")
        btn_new_tab.setToolTip("Новая вкладка")
        btn_new_tab.clicked.connect(lambda: self.add_new_tab())
        tb.addWidget(btn_new_tab)

        tb.addSeparator()
        
        # Unified Settings Menu
        btn_settings = QPushButton("⚙")
        btn_settings.setObjectName("ActionBtn")
        btn_settings.setToolTip("Settings")
        
        self.settings_menu = QMenu(btn_settings)
        self.settings_menu.setObjectName("SettingsMenu")
        
        # Bookmarks
        self.action_bookmarks = QAction("☆ Закладки", self, checkable=True)
        self.action_bookmarks.triggered.connect(self.toggle_bookmarks)
        self.settings_menu.addAction(self.action_bookmarks)
        self.settings_menu.addSeparator()

        # Tools
        action_studio = QAction("⚡ Studio (Proxy)", self)
        action_studio.triggered.connect(self.hacker_win.show)
        self.settings_menu.addAction(action_studio)
        
        action_emulation = QAction("📡 Network", self)
        action_emulation.triggered.connect(self.emulation_win.show)
        self.settings_menu.addAction(action_emulation)

        action_devtools = QAction("🔧 DevTools", self)
        action_devtools.triggered.connect(self.open_devtools)
        self.settings_menu.addAction(action_devtools)
        
        self.settings_menu.addSeparator()
        
        # New features
        action_screenshot = QAction("📸 Screenshot", self)
        action_screenshot.triggered.connect(self.take_screenshot)
        self.settings_menu.addAction(action_screenshot)
        
        action_js_console = QAction("⌨ JS Console", self)
        action_js_console.triggered.connect(self.open_js_console)
        self.settings_menu.addAction(action_js_console)
        
        self.settings_menu.addSeparator()

        # UA Switcher submenu
        ua_menu = self.settings_menu.addMenu("🌐 User-Agent")
        self.ua_actions = {}
        for ua_name, ua_str in [
            ("Default (Chrome)", ""),
            ("Mobile (iPhone)", "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"),
            ("Mobile (Android)", "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Mobile Safari/537.36"),
            ("Firefox", "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0"),
            ("Googlebot", "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"),
        ]:
            action = QAction(ua_name, self, checkable=True)
            action.setData(ua_str)
            action.triggered.connect(lambda checked, name=ua_name: self.switch_user_agent(name))
            ua_menu.addAction(action)
            self.ua_actions[ua_name] = action
        self.ua_actions["Default (Chrome)"].setChecked(True)
        
        self.settings_menu.addSeparator()
        
        action_clear_data = QAction("🗑 Clear All Data", self)
        action_clear_data.triggered.connect(self.clear_all_browser_data)
        self.settings_menu.addAction(action_clear_data)
        
        self.action_downloads = QAction("📂 Downloads", self)
        self.action_downloads.triggered.connect(self.open_downloads_folder)
        self.settings_menu.addAction(self.action_downloads)
        
        self.settings_menu.addSeparator()
        
        self.action_proxy = QAction("PROXY: OFF", self)
        self.action_proxy.triggered.connect(self.toggle_proxy)
        self.settings_menu.addAction(self.action_proxy)
        
        btn_settings.setMenu(self.settings_menu)
        tb.addWidget(btn_settings)

        # Открываем первую вкладку по умолчанию
        self.add_new_tab()

    def apply_theme(self, theme_name):
        if self.current_theme == theme_name: return
        self.current_theme = theme_name
        
        # Получаем новые стили и цвета
        self.current_theme_name = theme_name
        C, new_stylesheet = get_theme(theme_name)
        
        self.current_theme_bg = C['bg']
        
        if theme_name == 'theme-light-glass':
            self.current_theme_glow = QColor(96, 165, 250, 40)
            self.current_theme_glass = QColor(255, 255, 255, 180)
            self.current_theme_accent = QColor(96, 165, 250, 30)
            self.current_theme_border = QColor(0, 0, 0, 20)
        elif theme_name == 'theme-ocean-hybrid':
            self.current_theme_glow = QColor(14, 165, 233, 40)
            self.current_theme_glass = QColor(15, 23, 42, 210)
            self.current_theme_accent = QColor(14, 165, 233, 30)
            self.current_theme_border = QColor(255, 255, 255, 20)
        elif theme_name == 'theme-sunset':
            self.current_theme_glow = QColor(244, 63, 94, 40)
            self.current_theme_glass = QColor(30, 20, 30, 210)
            self.current_theme_accent = QColor(244, 63, 94, 30)
            self.current_theme_border = QColor(255, 255, 255, 20)
        elif theme_name == 'theme-cyber-pink':
            self.current_theme_glow = QColor(236, 72, 153, 40)
            self.current_theme_glass = QColor(26, 11, 28, 210)
            self.current_theme_accent = QColor(236, 72, 153, 30)
            self.current_theme_border = QColor(236, 72, 153, 20)
        elif theme_name == 'theme-mint-light':
            self.current_theme_glow = QColor(16, 185, 129, 40)
            self.current_theme_glass = QColor(255, 255, 255, 230)
            self.current_theme_accent = QColor(16, 185, 129, 30)
            self.current_theme_border = QColor(16, 185, 129, 20)
        elif theme_name == 'theme-amber-glow':
            self.current_theme_glow = QColor(245, 158, 11, 40)
            self.current_theme_glass = QColor(28, 25, 23, 210)
            self.current_theme_accent = QColor(245, 158, 11, 30)
            self.current_theme_border = QColor(245, 158, 11, 20)
        elif theme_name == 'theme-lavender-light':
            self.current_theme_glow = QColor(168, 85, 247, 40)
            self.current_theme_glass = QColor(255, 255, 255, 230)
            self.current_theme_accent = QColor(168, 85, 247, 30)
            self.current_theme_border = QColor(168, 85, 247, 20)
        elif theme_name == 'theme-soft-peach':
            self.current_theme_glow = QColor(249, 115, 22, 40)
            self.current_theme_glass = QColor(255, 255, 255, 230)
            self.current_theme_accent = QColor(249, 115, 22, 30)
            self.current_theme_border = QColor(249, 115, 22, 20)
        elif theme_name == 'theme-neon-cyan':
            self.current_theme_glow = QColor(34, 211, 238, 40)
            self.current_theme_glass = QColor(8, 51, 68, 210)
            self.current_theme_accent = QColor(34, 211, 238, 30)
            self.current_theme_border = QColor(34, 211, 238, 20)
        elif theme_name == 'theme-volcano':
            self.current_theme_glow = QColor(239, 68, 68, 40)
            self.current_theme_glass = QColor(42, 10, 10, 210)
            self.current_theme_accent = QColor(239, 68, 68, 30)
            self.current_theme_border = QColor(239, 68, 68, 20)
        elif theme_name == 'theme-adaptive':
            self.current_theme_glow = QColor(34, 211, 238, 40)
            self.current_theme_glass = QColor(8, 51, 68, 210)
            self.current_theme_accent = QColor(34, 211, 238, 30)
            self.current_theme_border = QColor(34, 211, 238, 20)
        else:
            self.current_theme_glow = QColor(139, 92, 246, 30)
            self.current_theme_glass = QColor(5, 5, 8, 230)
            self.current_theme_accent = QColor(59, 130, 246, 30)
            self.current_theme_border = QColor(255, 255, 255, 12)
        
        # Применяем новый QSS
        self.setStyleSheet(new_stylesheet)
        
        # Заставляем бары перерисоваться
        if hasattr(self, 'title_bar'): self.title_bar.update()
        for action in self.findChildren(GlassToolBar):
            action.update()
        self.update()

    def toggle_bookmarks(self, checked):
        if checked:
            self.bookmarks_bar.show()
        else:
            self.bookmarks_bar.hide()

    def open_downloads_folder(self):
        dl_path = os.path.join(os.path.expanduser("~"), "Downloads")
        os.startfile(dl_path)

    def toggle_proxy(self):
        self.proxy_enabled = not getattr(self, "proxy_enabled", False)
        if self.proxy_enabled:
            QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.HttpProxy, "127.0.0.1", 8085))
            self.action_proxy.setText("PROXY: ON (Активен)")
        else:
            QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
            self.action_proxy.setText("PROXY: OFF")
        
        if self.current_browser():
            self.current_browser().reload()

    def current_browser(self):
        """Возвращает текущий активный браузер QWebEngineView"""
        if self.tabs.count() > 0:
            return self.tabs.currentWidget()
        return None

    def paintEvent(self, event):
        if hasattr(self, 'current_theme_bg'):
            from PyQt6.QtGui import QPainter, QColor
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor(self.current_theme_bg))
        super().paintEvent(event)

    def adapt_theme_color(self, ok, browser):
        try:
            if getattr(self, 'current_theme_name', '') != 'theme-adaptive': return
            if browser != self.current_browser(): return
            js = """
            (function() {
                let m = document.querySelector('meta[name="theme-color"]');
                if (m && m.content) return m.content;
                
                // Raycast the exact visual center of the screen
                let el = document.elementFromPoint(window.innerWidth / 2, window.innerHeight / 2);
                while (el) {
                    let bg = window.getComputedStyle(el).backgroundColor;
                    if (bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return bg;
                    el = el.parentElement;
                }
                return '#0f172a'; // Ultimate dark fallback matching Astralis aesthetics
            })()
            """
            # Delay the JS execution to allow React/NextJS SPAs to fully hydrate and render 
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(800, lambda: browser.page().runJavaScript(js, self._apply_adaptive_color))
        except Exception as e:
            print(f"CRITICAL SLOT EXCEPTION (adapt_theme_color): {e}")

    def _apply_adaptive_color(self, color_str):
        if not color_str or color_str == 'rgba(0, 0, 0, 0)' or color_str == 'transparent': return
        try:
            from PyQt6.QtGui import QColor
            from theme import get_theme
            c = QColor(color_str)
            if c.isValid():
                hex_color = c.name()
                
                # Check if it's black and maybe artificially bump it slightly so it doesn't look totally off
                if hex_color == '#000000': hex_color = '#0a0a0a'
                
                self.current_theme_bg = hex_color
                self.current_theme_glass = QColor(c.red(), c.green(), c.blue(), 230)
                
                # FORCE update the radial gradients (Glows/Accents) over the toolbars to match the website, 
                # destroying the persistent Neon Cyan overlays that were washing out the adaptiveness.
                self.current_theme_accent = QColor(c.red(), c.green(), c.blue(), 40)
                self.current_theme_glow = QColor(c.red(), c.green(), c.blue(), 50)
                self.current_theme_border = QColor(255, 255, 255, 15)
                
                # REGENERATE STYLESHEET WITH ADAPTIVE COLOR
                _, new_qss = get_theme('theme-adaptive', adaptive_bg=hex_color)
                self.setStyleSheet(new_qss)
                
                # Force rapid-redraw of titlebar/toolbars to match the website theme
                if hasattr(self, 'title_bar'): self.title_bar.update()
                for action in self.findChildren(GlassToolBar):
                    action.update()
                self.update()
        except Exception as e:
            print("Adaptive color sync error:", e)

    def add_new_tab(self, qurl=None, label="Новая вкладка"):
        """Добавление новой вкладки"""
        if qurl is None:
            # При первом запуске показываем splash анимацию
            if self.tabs.count() == 0:
                splash_path = r"C:\WEB_Tools_Other\splash.html"
                qurl = QUrl.fromLocalFile(splash_path)
            else:
                home_path = r"C:\WEB_Tools_Other\home.html"
                qurl = QUrl.fromLocalFile(home_path)

        browser = QWebEngineView()
        # Инжект класса перехватывающего console.log
        page = CustomWebEnginePage(self.profile, browser, self.apply_theme)
        browser.setPage(page)
        # Связываем devtools
        browser.page().setDevToolsPage(self.devtools_view.page())
        
        browser.setUrl(qurl)

        i = self.tabs.addTab(browser, label)
        self.tabs.setCurrentIndex(i)

        # Обновление заголовка и url
        browser.urlChanged.connect(lambda q, b=browser: self.update_urlbar(q, b))
        browser.loadFinished.connect(lambda _, i=i, b=browser: self.update_tab_title(b))
        browser.loadFinished.connect(lambda ok, b=browser: self.capture_html(ok, b))
        browser.loadFinished.connect(lambda ok, b=browser: self.adapt_theme_color(ok, b))

    def update_tab_title(self, browser):
        i = self.tabs.indexOf(browser)
        if i != -1:
            title = browser.page().title()
            if not title:
                title = "Без имени"
            # Ограничиваем длину названия вкладки
            self.tabs.setTabText(i, title[:20] + '...' if len(title) > 20 else title)

    def current_tab_changed(self, i):
        browser = self.current_browser()
        if browser:
            qurl = browser.url()
            self.update_urlbar(qurl, browser)
            if getattr(self, 'current_theme_name', '') == 'theme-adaptive':
                self.adapt_theme_color(True, browser)

    def update_urlbar(self, q, browser=None):
        if browser is not self.current_browser():
            return
        
        url_str = q.toString()
        # Скрываем локальный путь домашней страницы для эстетики
        if ("home.html" in url_str or "splash.html" in url_str) and "file:///" in url_str:
            self.url_bar.setText("")
        else:
            self.url_bar.setText(url_str)

    def close_tab(self, i):
        if self.tabs.count() < 2:
            return # Оставляем хотя бы одну вкладку
        browser = self.tabs.widget(i)
        self.tabs.removeTab(i)
        browser.deleteLater()

    # --- ЗАГРУЗКИ (DOWNLOADS) ---
    def on_download_requested(self, download):
        """Обработка скачиваний — стандартный диалог сохранения"""
        suggested = download.downloadFileName()
        dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        default_path = os.path.join(dl_dir, suggested)
        
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить файл", default_path)
        if path:
            download.setDownloadDirectory(os.path.dirname(path))
            download.setDownloadFileName(os.path.basename(path))
            download.accept()
        else:
            download.cancel()

    # --- ДАМПЕР КУКОВ ---
    def clone_current_site(self):
        """Полностью клонирует текущий сайт (HTML + assets)"""
        browser = self.current_browser()
        if not browser: return
        
        url = browser.url()
        host = url.host() if url.isValid() else "website"
        default_path = os.path.join(os.path.expanduser("~"), "Downloads", f"{host}_clone.html")
        
        path, _ = QFileDialog.getSaveFileName(self, "Клонировать сайт (Полностью)", default_path, "Webpage Complete (*.html)")
        if path:
            browser.page().save(path, QWebEngineDownloadRequest.SavePageFormat.CompleteHtmlSaveFormat)
            QMessageBox.information(self, "Запущено", f"Клонирование сайта началось!\nВсе файлы стилей, скриптов и картинки будут сохранены рядом с HTML файлом в папке '_files'.")

    def dump_all_cookies(self):
        self.profile.cookieStore().loadAllCookies()
        folder = QFileDialog.getExistingDirectory(self, "Select Folder for Cookies")
        if not folder: return

        self.cookie_buffer = []
        self.profile.cookieStore().cookieAdded.connect(self._collect_cookie)
        self.profile.cookieStore().loadAllCookies()

        from PyQt6.QtCore import QTimer
        QTimer.singleShot(1000, lambda: self._save_collected_cookies(folder))

    def _collect_cookie(self, cookie: QNetworkCookie):
        c_dict = {
            "name": bytearray(cookie.name()).decode(),
            "value": bytearray(cookie.value()).decode(),
            "domain": cookie.domain(),
            "path": cookie.path(),
            "expiration": cookie.expirationDate().toString(),
            "secure": cookie.isSecure(),
            "httpOnly": cookie.isHttpOnly()
        }
        self.cookie_buffer.append(c_dict)

    def _save_collected_cookies(self, folder):
        try:
            try:
                self.profile.cookieStore().cookieAdded.disconnect(self._collect_cookie)
            except:
                pass

            path = os.path.join(folder, "full_cookies.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.cookie_buffer, f, indent=4, ensure_ascii=False)

            QMessageBox.information(self, "Success", f"Dumped {len(self.cookie_buffer)} cookies to:\n{path}")
        except Exception as e:
            print("Cookie save error:", e)

    def bypass_to_admin(self):
        if inject_xoady_cookie is None:
            QMessageBox.warning(self, "Admin Bypass", "❌ admin_bypass module not available (PyJWT missing?)")
            return
        inject_xoady_cookie(self.profile.cookieStore())
        browser = self.current_browser()
        if browser:
            browser.reload()
            QMessageBox.information(self, "Admin Bypass", "✅ ADMIN injected!\nPage reloaded.")
            browser.setUrl(QUrl("https://astralisclient.ru/admin"))

    # --- ЗАКЛАДКИ (FIXED) ---
    def load_bookmarks(self):
        self.bookmarks_bar.clear()
        if not os.path.exists(BOOKMARKS_FILE): return
        try:
            with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
                for item in json.load(f):
                    action = QAction(item["title"], self)
                    action.triggered.connect(lambda checked, u=item["url"]: self.load_url(u))
                    self.bookmarks_bar.addAction(action)
        except Exception as e:
            print("Error loading bookmarks:", e)

    def add_bookmark(self):
        browser = self.current_browser()
        if not browser: return

        data = []
        if os.path.exists(BOOKMARKS_FILE):
            try:
                with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except:
                pass

        title = browser.title() or browser.url().toString()
        data.append({"title": title, "url": browser.url().toString()})

        try:
            with open(BOOKMARKS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not save bookmark: {e}")

        self.load_bookmarks()

    def load_url(self, url):
        browser = self.current_browser()
        if browser:
            browser.setUrl(QUrl(url))
            self.url_bar.setText(url)

    # --- СТАНДАРТНЫЕ ФУНКЦИИ ---
    def go(self):
        u = self.url_bar.text().strip()
        if not u: return
        
        # Если ввели просто запрос в поисковик
        if '.' not in u and not u.startswith("http://") and not u.startswith("https://") and not u.startswith("file://"):
            u = "https://duckduckgo.com/?q=" + u
        elif not u.startswith("http://") and not u.startswith("https://") and not u.startswith("file://"): 
            u = "https://" + u
            
        browser = self.current_browser()
        if browser:
            browser.setUrl(QUrl(u))

    def hard_reload(self):
        self.profile.clearHttpCache()
        browser = self.current_browser()
        if browser:
            browser.reload()

    def open_devtools(self):
        self.devtools_win.show()
        browser = self.current_browser()
        if browser:
            browser.page().triggerAction(QWebEnginePage.WebAction.InspectElement)

    def capture_html(self, ok, browser):
        if ok and browser == self.current_browser():
            # self.url_bar.setText(browser.url().toString())
            pass # update_urlbar is handling this
            
        if ok and browser:
            browser.page().toHtml(lambda h: self.save_html(h, browser.url().toString()))

    def save_html(self, html, url_str):
        NETWORK_CACHE[url_str] = html
        self.hacker_win.add_log(url_str, "GET", "text/html", {})

    def on_log(self, fid, m, u, s, c, req_headers_json="{}"):
        try:
            try:
                req_headers = json.loads(req_headers_json)
            except:
                req_headers = {}
                
            self.hacker_win.add_log(u, m, c)
            if hasattr(self, 'emulation_win'):
                self.emulation_win.add_network_log(fid, m, u, s, c, req_headers)
        except Exception as e:
            print(f"CRITICAL SLOT EXCEPTION (on_log): {e}")

    def _on_intercept_hit(self, url, body, ctype):
        """Перенаправляет сигнал перехвата в EmulationWindow"""
        if hasattr(self, 'emulation_win'):
            self.emulation_win.show()
            self.emulation_win.activateWindow()
            self.emulation_win.on_intercept_hit(url, body, ctype)

    # --- RELOAD ---
    def hard_reload(self):
        """Очистить кеш и перезагрузить текущую страницу"""
        browser = self.current_browser()
        if not browser: return
        self.profile.clearHttpCache()
        browser.triggerPageAction(QWebEnginePage.WebAction.ReloadAndBypassCache)

    # --- NEW FEATURES ---
    
    def toggle_page_freeze(self):
        """Заморозить / разморозить текущую страницу через JS"""
        browser = self.current_browser()
        if not browser: return
        
        if self.page_paused:
            # ▶ UNFREEZE
            browser.page().runJavaScript("""
                if(window.__origSetTimeout) window.setTimeout = window.__origSetTimeout;
                if(window.__origSetInterval) window.setInterval = window.__origSetInterval;
                if(window.__origRAF) window.requestAnimationFrame = window.__origRAF;
                if(window.__origFetch) window.fetch = window.__origFetch;
                if(window.__origXHROpen) XMLHttpRequest.prototype.open = window.__origXHROpen;
                document.getAnimations().forEach(a => a.play());
                document.querySelectorAll('video, audio').forEach(m => m.play());
                document.body.style.pointerEvents = '';
                if(document.getElementById('__freeze_overlay')) document.getElementById('__freeze_overlay').remove();
                console.log('[FREEZE] Page unfrozen');
            """)
            self.page_paused = False
            self.btn_pause.setText("⏸")
            self.btn_pause.setToolTip("Заморозить страницу")
        else:
            # ⏸ FREEZE — убиваем все таймеры, анимации, fetch, XHR
            browser.page().runJavaScript("""
                // Сохраняем оригиналы
                window.__origSetTimeout = window.__origSetTimeout || window.setTimeout;
                window.__origSetInterval = window.__origSetInterval || window.setInterval;
                window.__origRAF = window.__origRAF || window.requestAnimationFrame;
                window.__origFetch = window.__origFetch || window.fetch;
                window.__origXHROpen = window.__origXHROpen || XMLHttpRequest.prototype.open;
                
                // Убиваем все существующие таймеры
                for(let i = 1; i < 99999; i++) { clearTimeout(i); clearInterval(i); }
                
                // Блокируем создание новых
                window.setTimeout = function() { return 0; };
                window.setInterval = function() { return 0; };
                window.requestAnimationFrame = function() { return 0; };
                window.fetch = function() { return new Promise(() => {}); };
                XMLHttpRequest.prototype.open = function() {};
                
                // Стопим медиа и анимации
                document.querySelectorAll('video, audio').forEach(m => m.pause());
                document.getAnimations().forEach(a => a.pause());
                
                // Блокируем клики + визуальный оверлей
                document.body.style.pointerEvents = 'none';
                if(!document.getElementById('__freeze_overlay')) {
                    let ov = document.createElement('div');
                    ov.id = '__freeze_overlay';
                    ov.style.cssText = 'position:fixed;top:8px;right:8px;background:rgba(239,68,68,0.9);color:#fff;padding:4px 12px;border-radius:6px;font:600 12px/1.5 system-ui;z-index:999999;pointer-events:none;';
                    ov.textContent = '⏸ FROZEN';
                    document.body.appendChild(ov);
                }
                console.log('[FREEZE] Page frozen');
            """)
            self.page_paused = True
            self.btn_pause.setText("▶")
            self.btn_pause.setToolTip("Разморозить страницу")
    
    def take_screenshot(self):
        """Сохранить скриншот текущей страницы"""
        browser = self.current_browser()
        if not browser: return
        
        from PyQt6.QtCore import QDateTime
        timestamp = QDateTime.currentDateTime().toString("yyyyMMdd_HHmmss")
        dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        default_name = f"screenshot_{timestamp}.png"
        
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить скриншот", 
            os.path.join(dl_dir, default_name), "Images (*.png)")
        if not path: return
        
        # Grab the web engine view
        pixmap = browser.grab()
        pixmap.save(path, "PNG")
        QMessageBox.information(self, "Screenshot", f"✅ Сохранено: {os.path.basename(path)}")
    
    def open_js_console(self):
        """Быстрый JS Console — запуск произвольного JS на текущей странице"""
        browser = self.current_browser()
        if not browser: return
        
        from PyQt6.QtWidgets import QInputDialog
        code, ok = QInputDialog.getMultiLineText(self, "JS Console", 
            "Введи JavaScript для выполнения на текущей странице:",
            "document.title")
        if ok and code.strip():
            browser.page().runJavaScript(code.strip(), 0, lambda result: 
                QMessageBox.information(self, "JS Result", 
                    f"Результат:\n{str(result)[:500]}") if result is not None else None)
    
    def switch_user_agent(self, selected_name):
        """Переключить User-Agent"""
        for name, action in self.ua_actions.items():
            action.setChecked(name == selected_name)
        
        ua_str = self.ua_actions[selected_name].data()
        if ua_str:
            self.profile.setHttpUserAgent(ua_str)
        else:
            # Reset to default
            self.profile.setHttpUserAgent("")
        
        # Reload current page
        browser = self.current_browser()
        if browser:
            browser.reload()
    
    def clear_all_browser_data(self):
        """Очистить все данные браузера: куки, кеш, storage"""
        reply = QMessageBox.question(self, "Clear All Data", 
            "Удалить все куки, кеш и данные сайтов?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply == QMessageBox.StandardButton.Yes:
            self.profile.cookieStore().deleteAllCookies()
            self.profile.clearHttpCache()
            self.profile.clearAllVisitedLinks()
            
            # Clear via JS
            browser = self.current_browser()
            if browser:
                browser.page().runJavaScript("""
                    localStorage.clear();
                    sessionStorage.clear();
                    if (caches) caches.keys().then(k => k.forEach(c => caches.delete(c)));
                """)
            
            QMessageBox.information(self, "Done", "✅ Все данные очищены!\nСтраница будет перезагружена.")
            if browser:
                browser.reload()

    def closeEvent(self, e):
        self.hacker_win.close()
        self.emulation_win.close()
        self.devtools_win.close()
        e.accept()


if __name__ == "__main__":
    import traceback
    import shutil

    def deploy_web_assets():
        target_dir = r"C:\WEB_Tools_Other"
        try:
            os.makedirs(target_dir, exist_ok=True)
            from webtools import web_assets
            import web_assets
            import base64
            
            for f_name, b64_data in web_assets.ASSETS.items():
                target_path = os.path.join(target_dir, f_name)
                # Write file directly from base64 string
                with open(target_path, "wb") as out_f:
                    out_f.write(base64.b64decode(b64_data))
        except Exception as e:
            print(f"Error deploying embedded web assets: {e}")

    deploy_web_assets()

    def crash_handler(exc_type, exc_value, exc_tb):
        """Ловит необработанные исключения и пишет в crash_log.txt"""
        crash_info = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
        print(f"UNHANDLED EXCEPTION:\n{crash_info}")
        try:
            log_path = os.path.join(os.path.dirname(__file__), "crash_log.txt")
            with open(log_path, "w", encoding="utf-8") as f:
                f.write(crash_info)
        except:
            pass

    sys.excepthook = crash_handler

    try:
        app = QApplication(sys.argv)
        w = BrowserMainWindow()
        w.show()
        sys.exit(app.exec())
    except Exception as e:
        crash_handler(type(e), e, e.__traceback__)
        sys.exit(1)
        # 1