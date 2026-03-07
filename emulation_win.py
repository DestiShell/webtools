# emulation_win.py
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QListWidget, QListWidgetItem, QLabel,
    QPushButton, QTextEdit, QFrame, QLineEdit, QTabWidget,
    QMessageBox, QDialog
)
from PyQt6.QtGui import QColor, QFont, QCursor
import json

from theme import get_theme
from proxy_core import INTERCEPT_RULES, NETWORK_CACHE, release_intercept

C, STYLESHEET = get_theme('theme-standard')


# ======== Live Intercept Dialog ========
class InterceptDialog(QDialog):
    """Модальное окно пер#1ехвата — фризит сайт пока пользователь не решит"""
    
    def __init__(self, url, body, ctype, parent=None):
        super().__init__(parent)
        self.url = url
        self.result_action = "send"  # send / block / pass
        self.result_body = None
        
        self.setWindowTitle("🎯 LIVE INTERCEPT")
        self.setMinimumSize(700, 500)
        self.setStyleSheet(f"""
            QDialog {{
                background-color: #0a0a0f;
                border: 2px solid rgba(34, 211, 238, 0.4);
            }}
            QLabel {{
                color: {C.get('text', '#fff')};
                font-family: 'Inter', sans-serif;
            }}
            QPushButton {{
                border-radius: 6px;
                padding: 10px 20px;
                font-weight: 600;
                font-size: 13px;
                cursor: pointer;
            }}
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        
        # Header
        header = QLabel("🎯 REQUEST INTERCEPTED")
        header.setStyleSheet("color: #22d3ee; font-size: 18px; font-weight: bold; letter-spacing: 1px;")
        layout.addWidget(header)
        
        # URL display
        url_display = url if len(url) <= 80 else url[:77] + "..."
        url_label = QLabel(f"URL: {url_display}")
        url_label.setStyleSheet("color: #a1a1aa; font-family: Consolas, monospace; font-size: 12px;")
        url_label.setWordWrap(True)
        layout.addWidget(url_label)
        
        ctype_label = QLabel(f"Content-Type: {ctype}")
        ctype_label.setStyleSheet("color: #facc15; font-size: 11px;")
        layout.addWidget(ctype_label)
        
        # Separator
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: rgba(34, 211, 238, 0.2);")
        layout.addWidget(sep)
        
        # Response editor
        edit_label = QLabel("Response Body (редактируй и отправляй):")
        edit_label.setStyleSheet("color: #a1a1aa; font-weight: bold; font-size: 12px;")
        layout.addWidget(edit_label)
        
        self.editor = QTextEdit()
        self.editor.setStyleSheet(f"""
            QTextEdit {{
                background-color: #000000;
                border: 1px solid rgba(34, 211, 238, 0.3);
                border-radius: 8px;
                padding: 15px;
                color: #22d3ee;
                font-family: Consolas, monospace;
                font-size: 14px;
                selection-background-color: rgba(34, 211, 238, 0.3);
            }}
        """)
        
        # Try to pretty-print JSON
        try:
            parsed = json.loads(body)
            self.editor.setText(json.dumps(parsed, indent=2, ensure_ascii=False))
        except:
            self.editor.setText(body)
        
        layout.addWidget(self.editor, stretch=1)
        
        # Action buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        btn_send = QPushButton("✏️ Send Modified")
        btn_send.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0891b2, stop:1 #22d3ee);
                color: white;
                border: none;
                font-size: 14px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06b6d4, stop:1 #67e8f9);
            }
        """)
        btn_send.clicked.connect(self.send_modified)
        btn_layout.addWidget(btn_send, stretch=2)
        
        btn_pass = QPushButton("⏭ Send Original")
        btn_pass.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.05);
                color: #a1a1aa;
                border: 1px solid rgba(255, 255, 255, 0.1);
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.1);
                color: white;
            }
        """)
        btn_pass.clicked.connect(self.send_original)
        btn_layout.addWidget(btn_pass, stretch=1)
        
        btn_block = QPushButton("🚫 Block")
        btn_block.setStyleSheet("""
            QPushButton {
                background: rgba(239, 68, 68, 0.15);
                color: #ef4444;
                border: 1px solid rgba(239, 68, 68, 0.3);
            }
            QPushButton:hover {
                background: rgba(239, 68, 68, 0.25);
            }
        """)
        btn_block.clicked.connect(self.do_block)
        btn_layout.addWidget(btn_block, stretch=1)
        
        layout.addLayout(btn_layout)
    
    def send_modified(self):
        self.result_action = "send"
        self.result_body = self.editor.toPlainText()
        self.accept()
    
    def send_original(self):
        self.result_action = "send"
        self.result_body = None  # None = don't modify
        self.accept()
    
    def do_block(self):
        self.result_action = "block"
        self.result_body = None
        self.accept()
    
    def closeEvent(self, event):
        # Если закрыли окно — пропускаем оригинал
        if self.result_action not in ("send", "block"):
            self.result_action = "send"
            self.result_body = None
        super().closeEvent(event)


class EmulationWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Network Emulations")
        self.resize(1200, 750)
        self.setStyleSheet(STYLESHEET)
        
        from PyQt6.QtWidgets import QStyleFactory
        self.setStyle(QStyleFactory.create('Fusion'))

        self.requests_data = {} # fid -> details dict
        
        central = QWidget()
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)
        
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Header
        header = QFrame()
        header.setFixedHeight(60)
        header.setObjectName("TitleBar")
        h_layout = QHBoxLayout(header)
        title = QLabel("NETWORK & EMULATIONS")
        title.setStyleSheet(f"color: {C.get('text', '#fff')}; font-size: 16px; font-weight: bold; letter-spacing: 1px;")
        h_layout.addWidget(title)
        
        self.btn_clear = QPushButton("Clear Logs")
        self.btn_clear.setObjectName("ActionButton")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.clicked.connect(self.clear_logs)
        h_layout.addStretch()
        h_layout.addWidget(self.btn_clear)
        layout.addWidget(header)
        
        # Main Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setStyleSheet("QSplitter::handle { background-color: rgba(255, 255, 255, 0.05); }")
        
        # ======== Left Panel (Requests List + Search) ========
        left_panel = QWidget()
        left_panel.setMinimumWidth(350)
        l_layout = QVBoxLayout(left_panel)
        l_layout.setContentsMargins(10, 10, 5, 10)
        l_layout.setSpacing(6)
        
        # Search bar
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Фильтр по URL, методу...")
        self.search_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: rgba(0,0,0,0.3);
                border: 1px solid {C.get('border', 'rgba(255,255,255,0.1)')};
                border-radius: 8px;
                padding: 8px 12px;
                color: {C.get('text', '#fff')};
                font-size: 13px;
            }}
            QLineEdit:focus {{
                border: 1px solid {C.get('accent', '#3b82f6')};
            }}
        """)
        self.search_input.textChanged.connect(self.filter_list)
        l_layout.addWidget(self.search_input)
        
        self.list_widget = QListWidget()
        self.list_widget.setObjectName("LogList")
        self.list_widget.setStyleSheet(f"""
            QListWidget {{
                background-color: {C.get('hover_dark', 'rgba(0,0,0,0.3)')};
                border: 1px solid {C.get('border', 'rgba(255,255,255,0.1)')};
                border-radius: 8px;
                padding: 5px;
                color: {C.get('text', '#fff')};
            }}
            QListWidget::item {{
                padding: 12px;
                border-bottom: 1px solid {C.get('border', 'rgba(255,255,255,0.05)')};
                border-radius: 4px;
            }}
            QListWidget::item:selected {{
                background-color: {C.get('active', 'rgba(255,255,255,0.1)')};
            }}
        """)
        self.list_widget.itemClicked.connect(self.on_request_selected)
        l_layout.addWidget(self.list_widget)
        splitter.addWidget(left_panel)
        
        # ======== Right Panel (Tabs: Details / Interceptor) ========
        right_panel = QWidget()
        r_layout = QVBoxLayout(right_panel)
        r_layout.setContentsMargins(5, 10, 10, 10)
        r_layout.setSpacing(6)
        
        self.right_tabs = QTabWidget()
        
        # --- TAB 1: Network Details ---
        details_tab = QWidget()
        dt_layout = QVBoxLayout(details_tab)
        dt_layout.setContentsMargins(0, 10, 0, 0)

        self.details_view = QTextEdit()
        self.details_view.setReadOnly(True)
        self.details_view.setStyleSheet(f"""
            QTextEdit {{
                background-color: {C.get('hover_dark', 'rgba(0,0,0,0.3)')};
                border: 1px solid {C.get('border', 'rgba(255,255,255,0.1)')};
                border-radius: 8px;
                padding: 15px;
                color: {C.get('text', '#fff')};
                font-family: Consolas, monospace;
                font-size: 13px;
            }}
        """)
        dt_layout.addWidget(self.details_view, stretch=3)
        
        # cURL section
        emul_title_layout = QHBoxLayout()
        emul_title = QLabel("cURL")
        emul_title.setStyleSheet("color: #a1a1aa; font-weight: bold;")
        
        btn_copy = QPushButton("📋 Copy")
        btn_copy.setObjectName("ActionButton")
        btn_copy.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy.clicked.connect(self.copy_curl)
        
        # Quick intercept buttons
        self.btn_intercept_this = QPushButton("🎯 Intercept")
        self.btn_intercept_this.setObjectName("InjectButton")
        self.btn_intercept_this.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_intercept_this.clicked.connect(self.intercept_selected_url)
        
        self.btn_block_this = QPushButton("🚫 Block")
        self.btn_block_this.setObjectName("ActionButton")
        self.btn_block_this.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_block_this.setStyleSheet("""
            QPushButton { background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); color: #ef4444; border-radius: 6px; padding: 6px 12px; font-weight: 600; }
            QPushButton:hover { background: rgba(239, 68, 68, 0.2); }
        """)
        self.btn_block_this.clicked.connect(self.block_selected_url)
        
        emul_title_layout.addWidget(emul_title)
        emul_title_layout.addStretch()
        emul_title_layout.addWidget(self.btn_intercept_this)
        emul_title_layout.addWidget(self.btn_block_this)
        emul_title_layout.addWidget(btn_copy)
        dt_layout.addLayout(emul_title_layout)
        
        self.curl_view = QTextEdit()
        self.curl_view.setReadOnly(True)
        self.curl_view.setStyleSheet(f"""
            QTextEdit {{
                background-color: #000000;
                border: 1px solid {C.get('accent', '#3b82f6')};
                border-radius: 8px;
                padding: 15px;
                color: #22c55e;
                font-family: Consolas, monospace;
                font-size: 13px;
            }}
        """)
        dt_layout.addWidget(self.curl_view, stretch=1)
        self.right_tabs.addTab(details_tab, "📡 Network")
        
        # --- TAB 2: Interceptor Rules ---
        interceptor_tab = QWidget()
        it_layout = QVBoxLayout(interceptor_tab)
        it_layout.setContentsMargins(0, 10, 0, 0)
        it_layout.setSpacing(8)
        
        # URL input for manual interception
        url_input_layout = QHBoxLayout()
        self.intercept_url_input = QLineEdit()
        self.intercept_url_input.setPlaceholderText("URL / паттерн (напр. /api/me)")
        self.intercept_url_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: rgba(0,0,0,0.3);
                border: 1px solid {C.get('border', 'rgba(255,255,255,0.1)')};
                border-radius: 8px;
                padding: 8px 12px;
                color: {C.get('text', '#fff')};
                font-size: 13px;
            }}
            QLineEdit:focus {{ border: 1px solid #22d3ee; }}
        """)
        url_input_layout.addWidget(self.intercept_url_input, stretch=1)
        
        btn_add_live = QPushButton("🎯 Live Intercept")
        btn_add_live.setObjectName("InjectButton")
        btn_add_live.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_add_live.clicked.connect(lambda: self.add_intercept_rule("live"))
        url_input_layout.addWidget(btn_add_live)
        
        btn_add_block = QPushButton("🚫 Block")
        btn_add_block.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_add_block.setStyleSheet("""
            QPushButton { background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); color: #ef4444; border-radius: 6px; padding: 6px 12px; font-weight: 600; }
            QPushButton:hover { background: rgba(239, 68, 68, 0.2); }
        """)
        btn_add_block.clicked.connect(lambda: self.add_intercept_rule("block"))
        url_input_layout.addWidget(btn_add_block)
        
        it_layout.addLayout(url_input_layout)
        
        # Info
        info = QLabel("🎯 Live = сайт фризится, открывается окно для редактирования ответа\n🚫 Block = запрос возвращает 403, данные не доходят до сайта")
        info.setStyleSheet("color: #52525b; font-size: 11px;")
        info.setWordWrap(True)
        it_layout.addWidget(info)
        
        # Rules list
        rules_label = QLabel("Активные правила:")
        rules_label.setStyleSheet("color: #a1a1aa; font-weight: bold; font-size: 12px;")
        it_layout.addWidget(rules_label)
        
        self.rules_list = QListWidget()
        self.rules_list.setStyleSheet(f"""
            QListWidget {{
                background-color: rgba(0,0,0,0.3);
                border: 1px solid {C.get('border', 'rgba(255,255,255,0.1)')};
                border-radius: 8px;
                padding: 5px;
                color: {C.get('text', '#fff')};
                font-family: Consolas, monospace;
                font-size: 12px;
            }}
            QListWidget::item {{
                padding: 8px 10px;
                border-radius: 4px;
            }}
            QListWidget::item:selected {{
                background-color: rgba(34, 211, 238, 0.1);
            }}
        """)
        it_layout.addWidget(self.rules_list, stretch=1)
        
        # Rule action buttons
        rule_btns = QHBoxLayout()
        
        btn_remove_rule = QPushButton("🗑 Remove Selected")
        btn_remove_rule.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_remove_rule.setStyleSheet("""
            QPushButton { background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.3); color: #ef4444; border-radius: 6px; padding: 8px 16px; font-weight: 600; }
            QPushButton:hover { background: rgba(239, 68, 68, 0.2); }
        """)
        btn_remove_rule.clicked.connect(self.remove_selected_rule)
        rule_btns.addWidget(btn_remove_rule)
        
        btn_clear_rules = QPushButton("Clear All")
        btn_clear_rules.setObjectName("ActionButton")
        btn_clear_rules.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear_rules.clicked.connect(self.clear_all_rules)
        rule_btns.addWidget(btn_clear_rules)
        
        rule_btns.addStretch()
        it_layout.addLayout(rule_btns)
        
        self.right_tabs.addTab(interceptor_tab, "🎯 Interceptor")
        
        r_layout.addWidget(self.right_tabs)
        
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        
        layout.addWidget(splitter)
        
        self.current_curl = ""
        self.selected_url = ""

    # ============ Live Intercept Handler ============
    
    def on_intercept_hit(self, url, body, ctype):
        """Вызывается через сигнал когда proxy поймал URL — показываем диалог"""
        dialog = InterceptDialog(url, body, ctype, self)
        dialog.exec()  # Модальный — блокирует GUI пока пользователь не решит
        
        # Отпускаем запрос с решением пользователя
        release_intercept(url, dialog.result_action, dialog.result_body)

    # ============ Network Logging ============
    
    def add_network_log(self, fid, method, url, status, ctype, headers):
        if any(ext in url for ext in [".woff", ".ttf", ".png", ".jpg", ".webp", ".gif", ".ico", ".svg"]):
            return
            
        data = {
            "id": fid,
            "method": method,
            "url": url,
            "status": status,
            "ctype": ctype,
            "headers": headers
        }
        self.requests_data[fid] = data
        
        # Check if intercepted
        intercepted = ""
        for pattern in INTERCEPT_RULES:
            if pattern in url or pattern == url:
                action = INTERCEPT_RULES[pattern]["action"]
                intercepted = " 🎯" if action == "live" else " 🚫"
                break
        
        host = url.split("/")[2] if "//" in url else url
        path = "/" + "/".join(url.split("/")[3:])
        if len(path) > 40: path = path[:37] + "..."
        
        item = QListWidgetItem(f"[{method}] {host}\n{path}{intercepted}")
        item.setData(Qt.ItemDataRole.UserRole, fid)
        self.list_widget.insertItem(0, item)
        
        if self.list_widget.count() > 100:
            removed = self.list_widget.takeItem(self.list_widget.count() - 1)
            rid = removed.data(Qt.ItemDataRole.UserRole)
            if rid in self.requests_data:
                del self.requests_data[rid]

    # ============ Search/Filter ============
    
    def filter_list(self, text):
        text = text.lower().strip()
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if not text:
                item.setHidden(False)
            else:
                item.setHidden(text not in item.text().lower())

    # ============ cURL Generation ============
    
    def generate_curl(self, data):
        url = data['url']
        method = data['method']
        headers = data['headers']
        parts = [f'curl -X {method} "{url}"']
        for k, v in headers.items():
            if k.lower() in ["accept-encoding", "content-length"]: 
                continue
            safe_v = v.replace('"', '\\"')
            parts.append(f'-H "{k}: {safe_v}"')
        return " ".join(parts)

    def on_request_selected(self, item):
        fid = item.data(Qt.ItemDataRole.UserRole)
        data = self.requests_data.get(fid)
        if not data: return
        
        self.selected_url = data['url']
        
        details = f"""
        <h2 style='color:#3b82f6; margin-bottom:5px;'>{data['method']} REQUEST</h2>
        <b style='color:#fff;'>URL:</b> <span style='color:#a1a1aa;'>{data['url']}</span><br><br>
        <h3 style='color:#22c55e; margin-bottom:5px;'>Response Info</h3>
        <b style='color:#fff;'>Status Code:</b> <span style='color:#0ea5e9;'>{data['status']}</span><br>
        <b style='color:#fff;'>Content-Type:</b> <span style='color:#facc15;'>{data['ctype']}</span><br><br>
        <h3 style='color:#8b5cf6; margin-bottom:5px;'>Captured Headers</h3>
        """
        for k, v in data['headers'].items():
            color = "#fbbf24" if any(x in k.lower() for x in ["auth", "token", "cookie"]) else "#a1a1aa"
            details += f"<b style='color:#cfcedd;'>{k}:</b> <span style='color:{color}; word-wrap: break-word;'>{v}</span><br>"
        self.details_view.setHtml(details)
        
        self.current_curl = self.generate_curl(data)
        self.curl_view.setText(self.current_curl)

    def copy_curl(self):
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.current_curl)
        self.btn_clear.setText("Copied!")
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(2000, lambda: self.btn_clear.setText("Clear Logs"))

    def clear_logs(self):
        self.list_widget.clear()
        self.requests_data.clear()
        self.details_view.clear()
        self.curl_view.clear()
        self.selected_url = ""

    # ============ Interceptor Rule Management ============
    
    def intercept_selected_url(self):
        if not self.selected_url: return
        self.intercept_url_input.setText(self.selected_url)
        self.add_intercept_rule("live")
        self.right_tabs.setCurrentIndex(1)
    
    def block_selected_url(self):
        if not self.selected_url: return
        self.intercept_url_input.setText(self.selected_url)
        self.add_intercept_rule("block")
        self.right_tabs.setCurrentIndex(1)
    
    def add_intercept_rule(self, action):
        url = self.intercept_url_input.text().strip()
        if not url: return
        
        ctype = "application/json"
        if url.endswith(".html") or url.endswith("/"): ctype = "text/html"
        elif url.endswith(".js"): ctype = "application/javascript"
        elif url.endswith(".css"): ctype = "text/css"
        
        INTERCEPT_RULES[url] = {
            "action": action,
            "response": "",
            "ctype": ctype
        }
        
        self.refresh_rules_list()
        self.intercept_url_input.clear()
        print(f"[INTERCEPTOR] {'🎯 LIVE' if action == 'live' else '🚫 BLOCK'}: {url}")
    
    def refresh_rules_list(self):
        self.rules_list.clear()
        for url, rule in INTERCEPT_RULES.items():
            icon = "🎯 LIVE" if rule["action"] == "live" else "🚫 BLOCK"
            display = url if len(url) <= 60 else url[:57] + "..."
            item = QListWidgetItem(f"{icon}  {display}")
            item.setData(Qt.ItemDataRole.UserRole, url)
            self.rules_list.addItem(item)
    
    def remove_selected_rule(self):
        item = self.rules_list.currentItem()
        if not item: return
        url = item.data(Qt.ItemDataRole.UserRole)
        if url in INTERCEPT_RULES:
            del INTERCEPT_RULES[url]
            print(f"[INTERCEPTOR] ❌ Removed: {url}")
        self.refresh_rules_list()
    
    def clear_all_rules(self):
        INTERCEPT_RULES.clear()
        self.refresh_rules_list()
        print("[INTERCEPTOR] All rules cleared")
