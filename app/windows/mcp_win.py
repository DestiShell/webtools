import json
import os
import sys
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.paths import PROJECT_ROOT
from mcp_ai.server import TOOLS, add_activity_listener

MCP_WIN_QSS = """
QMainWindow, QWidget#McpRoot {
    background-color: #0c0e12;
    color: #e4e4e7;
    font-family: 'Inter', 'Segoe UI', sans-serif;
    font-size: 12px;
}
QFrame#TopBar, QFrame#QuickBar {
    background-color: #12151c;
    border-bottom: 1px solid #232834;
}
QFrame#CardBox {
    background-color: #12151c;
    border: 1px solid #232834;
    border-radius: 6px;
}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {
    background-color: #161a23;
    border: 1px solid #272d3b;
    border-radius: 5px;
    padding: 6px 9px;
    color: #e4e4e7;
}
QPlainTextEdit {
    font-family: 'JetBrains Mono', 'Consolas', monospace;
    font-size: 11.5px;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {
    border: 1px solid #3b82f6;
}
QComboBox QAbstractItemView {
    background-color: #161a23;
    border: 1px solid #272d3b;
    color: #e4e4e7;
    selection-background-color: #2563eb;
}
QPushButton {
    background-color: #191e28;
    border: 1px solid #2a3140;
    border-radius: 5px;
    padding: 6px 12px;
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
QPushButton#SuccessBtn {
    background-color: rgba(16, 185, 129, 0.16);
    border: 1px solid rgba(16, 185, 129, 0.45);
    color: #34d399;
    font-weight: 600;
}
QPushButton#SuccessBtn:hover {
    background-color: rgba(16, 185, 129, 0.28);
}
QPushButton#DangerBtn {
    background-color: rgba(239, 68, 68, 0.14);
    border: 1px solid rgba(239, 68, 68, 0.4);
    color: #f87171;
    font-weight: 600;
}
QPushButton#DangerBtn:hover {
    background-color: rgba(239, 68, 68, 0.25);
}
QTabWidget::pane {
    border: none;
    background-color: #0c0e12;
}
QTabBar::tab {
    background: transparent;
    color: #8b93a6;
    padding: 8px 16px;
    border-bottom: 2px solid transparent;
    font-weight: 600;
}
QTabBar::tab:hover {
    color: #e4e4e7;
}
QTabBar::tab:selected {
    color: #3b82f6;
    border-bottom: 2px solid #3b82f6;
}
QTableWidget {
    background-color: #0e1015;
    alternate-background-color: #11141b;
    border: none;
    gridline-color: #1c202b;
    color: #d4d8e2;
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
"""


class McpManagerWindow(QMainWindow):
    activity_received = pyqtSignal(dict)
    server_state_changed = pyqtSignal()

    def __init__(self, mcp_daemon, bridge_controller, get_active_url_fn=None):
        super().__init__()
        self.daemon = mcp_daemon
        self.bridge_ctrl = bridge_controller
        self.get_active_url_fn = get_active_url_fn

        self.setWindowTitle("WebTools — AI MCP Server & Connection Hub")
        self.resize(960, 660)
        self.setStyleSheet(MCP_WIN_QSS)

        root = QWidget()
        root.setObjectName("McpRoot")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 1. Top Server Control Bar
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        t_lay = QHBoxLayout(top_bar)
        t_lay.setContentsMargins(14, 10, 14, 10)
        t_lay.setSpacing(10)

        self.lbl_badge = QLabel("ONLINE")
        t_lay.addWidget(self.lbl_badge)

        t_lay.addWidget(QLabel("Host:"))
        self.inp_host = QLineEdit(self.daemon.host)
        self.inp_host.setFixedWidth(110)
        t_lay.addWidget(self.inp_host)

        t_lay.addWidget(QLabel("MCP Port:"))
        self.spin_port = QSpinBox()
        self.spin_port.setRange(1024, 65535)
        self.spin_port.setValue(self.daemon.port)
        self.spin_port.setFixedWidth(90)
        t_lay.addWidget(self.spin_port)

        self.btn_apply_port = QPushButton("Apply / Restart")
        self.btn_apply_port.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply_port.clicked.connect(self.restart_on_new_port)
        t_lay.addWidget(self.btn_apply_port)

        self.btn_toggle = QPushButton("Stop Server")
        self.btn_toggle.setObjectName("DangerBtn")
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle.clicked.connect(self.toggle_server)
        t_lay.addWidget(self.btn_toggle)

        t_lay.addStretch()

        self.lbl_bridge_info = QLabel("")
        self.lbl_bridge_info.setStyleSheet("color: #8b93a6; font-size: 11px;")
        t_lay.addWidget(self.lbl_bridge_info)

        layout.addWidget(top_bar)

        # 2. Quick Endpoint & One-Click Copy Strip
        quick_bar = QFrame()
        quick_bar.setObjectName("QuickBar")
        q_lay = QHBoxLayout(quick_bar)
        q_lay.setContentsMargins(14, 10, 14, 10)
        q_lay.setSpacing(8)

        q_lay.addWidget(QLabel("MCP URL:"))
        self.inp_url = QLineEdit()
        self.inp_url.setReadOnly(True)
        self.inp_url.setStyleSheet("font-family: 'JetBrains Mono', 'Consolas', monospace; color: #60a5fa; font-weight: 600;")
        q_lay.addWidget(self.inp_url, 1)

        btn_copy_url = QPushButton("Copy URL")
        btn_copy_url.setObjectName("PrimaryBtn")
        btn_copy_url.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy_url.clicked.connect(lambda: self._copy_with_toast(self.daemon.endpoint_url, "Copied MCP URL"))
        q_lay.addWidget(btn_copy_url)

        btn_copy_http = QPushButton("Copy HTTP JSON")
        btn_copy_http.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy_http.clicked.connect(lambda: self._copy_with_toast(self._build_http_json(), "Copied HTTP mcp_config.json"))
        q_lay.addWidget(btn_copy_http)

        btn_copy_stdio = QPushButton("Copy Stdio JSON")
        btn_copy_stdio.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy_stdio.clicked.connect(lambda: self._copy_with_toast(self._build_stdio_json(), "Copied Stdio mcp_config.json"))
        q_lay.addWidget(btn_copy_stdio)

        btn_copy_prompt = QPushButton("Copy AI Test Prompt")
        btn_copy_prompt.setObjectName("SuccessBtn")
        btn_copy_prompt.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy_prompt.clicked.connect(lambda: self._copy_with_toast(self._build_ai_prompt(), "Copied AI Test Prompt"))
        q_lay.addWidget(btn_copy_prompt)

        layout.addWidget(quick_bar)

        # 3. Main Tabs: Connection Configs | Live AI Activity | 22 Tools Catalog
        self.tabs = QTabWidget()

        # Tab 1: Connection Config & Prompt Preview
        tab_cfg = QWidget()
        cfg_lay = QVBoxLayout(tab_cfg)
        cfg_lay.setContentsMargins(14, 12, 14, 12)
        cfg_lay.setSpacing(8)

        cfg_top = QHBoxLayout()
        cfg_top.addWidget(QLabel("Template Format:"))
        self.cmb_format = QComboBox()
        self.cmb_format.addItems([
            "HTTP Streamable Config (Cursor / Antigravity / Windsurf / Cline)",
            "Stdio Local Process Config (Claude Desktop / Universal)",
            "Ready Prompt for AI (Full Maximum Site Test)",
            "cURL Quick Handshake Test",
        ])
        self.cmb_format.currentIndexChanged.connect(self._refresh_config_preview)
        cfg_top.addWidget(self.cmb_format, 1)

        self.lbl_toast = QLabel("")
        self.lbl_toast.setStyleSheet("color: #34d399; font-weight: 600;")
        cfg_top.addWidget(self.lbl_toast)

        btn_copy_editor = QPushButton("Copy Shown Block")
        btn_copy_editor.setObjectName("PrimaryBtn")
        btn_copy_editor.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_copy_editor.clicked.connect(
            lambda: self._copy_with_toast(self.txt_preview.toPlainText(), "Copied current block")
        )
        cfg_top.addWidget(btn_copy_editor)

        cfg_lay.addLayout(cfg_top)

        self.txt_preview = QPlainTextEdit()
        self.txt_preview.setReadOnly(True)
        cfg_lay.addWidget(self.txt_preview, 1)

        self.tabs.addTab(tab_cfg, "Connection & AI Prompt")

        # Tab 2: Live AI Activity Log
        tab_log = QWidget()
        log_lay = QVBoxLayout(tab_log)
        log_lay.setContentsMargins(14, 12, 14, 12)
        log_lay.setSpacing(8)

        log_top = QHBoxLayout()
        self.lbl_log_count = QLabel("AI Requests: 0")
        self.lbl_log_count.setStyleSheet("color: #8b93a6;")
        log_top.addWidget(self.lbl_log_count)
        log_top.addStretch()

        btn_clear_log = QPushButton("Clear Activity Log")
        btn_clear_log.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear_log.clicked.connect(self._clear_activity_log)
        log_top.addWidget(btn_clear_log)
        log_lay.addLayout(log_top)

        self.tbl_activity = QTableWidget(0, 4)
        self.tbl_activity.setHorizontalHeaderLabels(["Time", "Status", "MCP Method / Tool", "Arguments / Details"])
        self.tbl_activity.setAlternatingRowColors(True)
        self.tbl_activity.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_activity.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_activity.verticalHeader().setVisible(False)
        ahdr = self.tbl_activity.horizontalHeader()
        ahdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        ahdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        ahdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        ahdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        log_lay.addWidget(self.tbl_activity, 1)

        self.tabs.addTab(tab_log, "Live AI Activity")

        # Tab 3: Tools Catalog
        tab_tools = QWidget()
        tools_lay = QVBoxLayout(tab_tools)
        tools_lay.setContentsMargins(14, 12, 14, 12)

        self.tbl_tools = QTableWidget(len(TOOLS), 2)
        self.tbl_tools.setHorizontalHeaderLabels(["Tool Name", "Capabilities Exposed to AI"])
        self.tbl_tools.setAlternatingRowColors(True)
        self.tbl_tools.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_tools.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_tools.verticalHeader().setVisible(False)
        thdr = self.tbl_tools.horizontalHeader()
        thdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        thdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for idx, t_def in enumerate(TOOLS):
            n_item = QTableWidgetItem(t_def["name"])
            n_item.setForeground(QColor("#60a5fa"))
            d_item = QTableWidgetItem(t_def["description"])
            self.tbl_tools.setItem(idx, 0, n_item)
            self.tbl_tools.setItem(idx, 1, d_item)
        tools_lay.addWidget(self.tbl_tools, 1)

        self.tabs.addTab(tab_tools, f"Exposed Tools ({len(TOOLS)})")

        layout.addWidget(self.tabs, 1)

        # Connect thread-safe live activity signal
        self.activity_received.connect(self._append_activity_row)
        add_activity_listener(lambda ev: self.activity_received.emit(ev))

        self.refresh_ui_state()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_ui_state()

    def _active_site_for_prompt(self) -> str:
        if callable(self.get_active_url_fn):
            u = (self.get_active_url_fn() or "").strip()
            if u.startswith(("http://", "https://")):
                return u
        return "https://example.com"

    def _build_http_json(self) -> str:
        cfg = {
            "mcpServers": {
                "webtools-live": {
                    "url": self.daemon.endpoint_url,
                }
            }
        }
        return json.dumps(cfg, indent=2, ensure_ascii=False)

    def _build_stdio_json(self) -> str:
        script_path = os.path.join(PROJECT_ROOT, "mcp_server.py")
        cfg = {
            "mcpServers": {
                "webtools-live": {
                    "command": sys.executable,
                    "args": [script_path],
                    "env": {
                        "PYTHONIOENCODING": "utf-8",
                        "WEBTOOLS_BRIDGE_PORT": str(self.bridge_ctrl.port),
                    },
                }
            }
        }
        return json.dumps(cfg, indent=2, ensure_ascii=False)

    def _build_ai_prompt(self) -> str:
        target = self._active_site_for_prompt()
        return (
            f"Подключись к MCP серверу WebTools ({self.daemon.endpoint_url}) и протестируй сайт {target} по максимуму:\n"
            "1. Запусти `site_full_audit` (проверь заголовки, куки, TLS, редиректы, стек, robots/sitemap).\n"
            "2. Запусти `site_crawl_and_extract` и `site_route_scan` (собери все скрытые API роуты, JS-бандлы, формы и sourcemaps).\n"
            "3. Открой сайт в живом браузере через `browser_navigate` с `enable_proxy: true`, сними `browser_extract_dom`, "
            "проверь ошибки в `browser_console_logs` и сделай `browser_screenshot`.\n"
            "4. Посмотри все реальные запросы фронта через `proxy_traffic` и исходники скриптов через `studio_workspace`.\n"
            "5. Прогони найденные параметры и API через `site_test_parameter_resilience` и `site_check_cors_and_methods`.\n"
            "6. Выдай полный технический отчет со всеми найденными багами, слабыми местами и эндпоинтами."
        )

    def _build_curl_test(self) -> str:
        return (
            f'curl -X POST "{self.daemon.endpoint_url}" '
            '-H "Content-Type: application/json" '
            '-d "{\\"jsonrpc\\":\\"2.0\\",\\"id\\":1,\\"method\\":\\"tools/list\\"}"'
        )

    def _refresh_config_preview(self):
        idx = self.cmb_format.currentIndex()
        if idx == 0:
            self.txt_preview.setPlainText(self._build_http_json())
        elif idx == 1:
            self.txt_preview.setPlainText(self._build_stdio_json())
        elif idx == 2:
            self.txt_preview.setPlainText(self._build_ai_prompt())
        else:
            self.txt_preview.setPlainText(self._build_curl_test())

    def refresh_ui_state(self):
        running = self.daemon.is_running
        self.spin_port.setValue(self.daemon.port)
        self.inp_host.setText(self.daemon.host)
        self.inp_url.setText(self.daemon.endpoint_url if running else f"STOPPED ({self.daemon.endpoint_url})")
        self.lbl_bridge_info.setText(
            f"Browser Bridge: 127.0.0.1:{self.bridge_ctrl.port}  |  MITM Proxy: 127.0.0.1:8085"
        )

        if running:
            self.lbl_badge.setText(f"● ONLINE :{self.daemon.port}")
            self.lbl_badge.setStyleSheet(
                "background: rgba(16, 185, 129, 0.16); color: #34d399; "
                "border: 1px solid rgba(16, 185, 129, 0.4); border-radius: 4px; "
                "padding: 4px 9px; font-weight: 700; font-size: 11px;"
            )
            self.btn_toggle.setText("Stop Server")
            self.btn_toggle.setObjectName("DangerBtn")
        else:
            self.lbl_badge.setText("● STOPPED")
            self.lbl_badge.setStyleSheet(
                "background: rgba(239, 68, 68, 0.16); color: #f87171; "
                "border: 1px solid rgba(239, 68, 68, 0.4); border-radius: 4px; "
                "padding: 4px 9px; font-weight: 700; font-size: 11px;"
            )
            self.btn_toggle.setText("Start Server")
            self.btn_toggle.setObjectName("SuccessBtn")

        self.btn_toggle.style().unpolish(self.btn_toggle)
        self.btn_toggle.style().polish(self.btn_toggle)
        self._refresh_config_preview()
        self.server_state_changed.emit()

    def restart_on_new_port(self):
        host = self.inp_host.text().strip() or "127.0.0.1"
        port = self.spin_port.value()
        ok = self.daemon.start(host=host, port=port, auto_fallback=False)
        if not ok:
            self._show_toast(f"Port {port} busy: {self.daemon.last_error}", error=True)
        else:
            self._show_toast(f"MCP running on {self.daemon.endpoint_url}")
        self.refresh_ui_state()

    def toggle_server(self):
        if self.daemon.is_running:
            self.daemon.stop()
            self._show_toast("MCP server stopped")
        else:
            host = self.inp_host.text().strip() or "127.0.0.1"
            port = self.spin_port.value()
            self.daemon.start(host=host, port=port, auto_fallback=True)
            self._show_toast(f"MCP started on :{self.daemon.port}")
        self.refresh_ui_state()

    def _copy_with_toast(self, text: str, msg: str):
        QApplication.clipboard().setText(text)
        self._show_toast(msg)

    def _show_toast(self, msg: str, error: bool = False):
        color = "#f87171" if error else "#34d399"
        self.lbl_toast.setStyleSheet(f"color: {color}; font-weight: 600;")
        self.lbl_toast.setText(msg)
        QTimer.singleShot(3000, lambda: self.lbl_toast.setText("") if self.lbl_toast.text() == msg else None)

    def _append_activity_row(self, ev: dict):
        row = 0
        self.tbl_activity.insertRow(row)
        t_item = QTableWidgetItem(ev.get("ts", ""))
        ok = ev.get("ok", True)
        s_item = QTableWidgetItem("OK" if ok else "ERR")
        s_item.setForeground(QColor("#34d399" if ok else "#f87171"))
        m_item = QTableWidgetItem(ev.get("method", ""))
        m_item.setForeground(QColor("#60a5fa"))
        d_item = QTableWidgetItem(ev.get("detail", ""))

        self.tbl_activity.setItem(row, 0, t_item)
        self.tbl_activity.setItem(row, 1, s_item)
        self.tbl_activity.setItem(row, 2, m_item)
        self.tbl_activity.setItem(row, 3, d_item)

        if self.tbl_activity.rowCount() > 250:
            self.tbl_activity.removeRow(self.tbl_activity.rowCount() - 1)
        self.lbl_log_count.setText(f"AI Requests: {self.tbl_activity.rowCount()}")

    def _clear_activity_log(self):
        self.tbl_activity.setRowCount(0)
        self.lbl_log_count.setText("AI Requests: 0")
