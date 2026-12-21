import json
import re
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QListWidget, QListWidgetItem, QSplitter,
    QTabWidget, QFrame, QSpinBox, QCheckBox
)

from app.ui.editor_widgets import CodeEditorWidget, SyntaxHighlighter
from app.core.proxy_core import (
    INTERCEPT_RULES, release_intercept, release_all_intercepts,
    smart_case_transform, match_url_pattern
)


INTERCEPT_STYLESHEET = """
QWidget#InterceptRoot {
    background-color: #0c0e12;
    color: #e4e4e7;
    font-family: 'Inter', 'Segoe UI', sans-serif;
    font-size: 12px;
}
QFrame#HeaderBar {
    background-color: #12151c;
    border-bottom: 1px solid #232834;
}
QFrame#QueuePanel {
    background-color: #101218;
    border-right: 1px solid #232834;
}
QFrame#ToolStrip {
    background-color: #13161f;
    border-bottom: 1px solid #232834;
}
QFrame#FooterBar {
    background-color: #12151c;
    border-top: 1px solid #232834;
}
QListWidget {
    background: transparent;
    border: none;
    outline: none;
    padding: 6px;
}
QListWidget::item {
    background-color: #151922;
    border: 1px solid #222733;
    border-radius: 5px;
    padding: 8px 10px;
    margin-bottom: 4px;
    color: #c8ccd4;
    font-family: 'JetBrains Mono', 'Consolas', monospace;
    font-size: 11px;
}
QListWidget::item:hover {
    background-color: #1b202c;
    border-color: #2f3747;
}
QListWidget::item:selected {
    background-color: rgba(59, 130, 246, 0.16);
    border: 1px solid #3b82f6;
    color: #ffffff;
}
QLineEdit, QSpinBox {
    background-color: #161a23;
    border: 1px solid #272d3b;
    border-radius: 4px;
    padding: 5px 8px;
    color: #e4e4e7;
    font-size: 12px;
}
QLineEdit:focus, QSpinBox:focus {
    border: 1px solid #3b82f6;
}
QTabWidget::pane {
    border: none;
    background: #0c0e12;
}
QTabBar::tab {
    background: transparent;
    color: #8b93a6;
    padding: 7px 14px;
    border-bottom: 2px solid transparent;
    font-weight: 600;
    font-size: 11px;
}
QTabBar::tab:hover {
    color: #e4e4e7;
}
QTabBar::tab:selected {
    color: #3b82f6;
    border-bottom: 2px solid #3b82f6;
}
QPushButton {
    background-color: #191e28;
    border: 1px solid #2a3140;
    border-radius: 4px;
    padding: 6px 12px;
    color: #d4d8e2;
    font-weight: 500;
    font-size: 12px;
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
QCheckBox {
    color: #9ca3af;
    spacing: 6px;
}
"""


class LiveInterceptWindow(QWidget):
    """
    Non-modal, independent live packet interceptor window.
    Does NOT open Network Suite and does NOT block clicks/scrolling on the main browser window.
    Supports queuing multiple paused requests/responses simultaneously.
    """
    rules_changed = pyqtSignal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.Window)
        self.setObjectName("InterceptRoot")
        self.setWindowTitle("WebTools — Live Packet Intercept")
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.resize(940, 620)
        self.setStyleSheet(INTERCEPT_STYLESHEET)

        # fid -> dict(kind, method, url, status, headers_text, body_text, ctype)
        self.queue = {}
        self.current_fid = None
        self._switching = False

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Header bar
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(42)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(14, 0, 14, 0)
        h_layout.setSpacing(10)

        self.badge_kind = QLabel("INTERCEPT")
        self.badge_kind.setStyleSheet(
            "background: rgba(59,130,246,0.18); color: #60a5fa; border: 1px solid rgba(59,130,246,0.4);"
            "border-radius: 3px; padding: 2px 7px; font-weight: 700; font-size: 10px; letter-spacing: 0.6px;"
        )
        h_layout.addWidget(self.badge_kind)

        self.lbl_summary = QLabel("No paused packets")
        self.lbl_summary.setStyleSheet("color: #e4e4e7; font-family: 'JetBrains Mono', monospace; font-size: 12px;")
        h_layout.addWidget(self.lbl_summary, 1)

        self.chk_topmost = QCheckBox("Pin on top")
        self.chk_topmost.setChecked(True)
        self.chk_topmost.toggled.connect(self._toggle_topmost)
        h_layout.addWidget(self.chk_topmost)

        self.lbl_queue_count = QLabel("Queue: 0")
        self.lbl_queue_count.setStyleSheet("color: #9ca3af; font-weight: 600; font-size: 11px;")
        h_layout.addWidget(self.lbl_queue_count)

        root_layout.addWidget(header)

        # Apply initial topmost without blocking interaction with other windows
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        # 2. Main Splitter: Left Queue | Right Editor
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)

        queue_panel = QFrame()
        queue_panel.setObjectName("QueuePanel")
        queue_panel.setMinimumWidth(210)
        queue_panel.setMaximumWidth(280)
        q_layout = QVBoxLayout(queue_panel)
        q_layout.setContentsMargins(0, 8, 0, 8)
        q_layout.setSpacing(4)

        q_title = QLabel("PAUSED FLOWS")
        q_title.setStyleSheet("color: #6b7280; font-size: 10px; font-weight: 700; letter-spacing: 0.8px; padding: 0 12px;")
        q_layout.addWidget(q_title)

        self.queue_list = QListWidget()
        self.queue_list.currentItemChanged.connect(self._on_queue_selected)
        q_layout.addWidget(self.queue_list, 1)

        splitter.addWidget(queue_panel)

        # Right side editor area
        right_widget = QWidget()
        r_layout = QVBoxLayout(right_widget)
        r_layout.setContentsMargins(0, 0, 0, 0)
        r_layout.setSpacing(0)

        # Quick Smart-Patch & Status Strip
        tool_strip = QFrame()
        tool_strip.setObjectName("ToolStrip")
        t_layout = QHBoxLayout(tool_strip)
        t_layout.setContentsMargins(12, 6, 12, 6)
        t_layout.setSpacing(8)

        self.lbl_status_code = QLabel("Status:")
        self.lbl_status_code.setStyleSheet("color: #9ca3af; font-size: 11px;")
        t_layout.addWidget(self.lbl_status_code)

        self.spin_status = QSpinBox()
        self.spin_status.setRange(100, 599)
        self.spin_status.setValue(200)
        self.spin_status.setFixedWidth(68)
        t_layout.addWidget(self.spin_status)

        t_layout.addSpacing(8)
        lbl_Quick = QLabel("Smart Replace:")
        lbl_Quick.setStyleSheet("color: #9ca3af; font-size: 11px;")
        t_layout.addWidget(lbl_Quick)

        self.inp_find = QLineEdit()
        self.inp_find.setPlaceholderText("Find (e.g. user)")
        self.inp_find.setMaximumWidth(140)
        t_layout.addWidget(self.inp_find)

        self.inp_replace = QLineEdit()
        self.inp_replace.setPlaceholderText("Replace (e.g. admin)")
        self.inp_replace.setMaximumWidth(140)
        self.inp_replace.returnPressed.connect(self._apply_inline_smart_replace)
        t_layout.addWidget(self.inp_replace)

        btn_smart_apply = QPushButton("Apply Smart Case")
        btn_smart_apply.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_smart_apply.clicked.connect(self._apply_inline_smart_replace)
        t_layout.addWidget(btn_smart_apply)

        t_layout.addStretch()

        btn_fmt = QPushButton("Format JSON")
        btn_fmt.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_fmt.clicked.connect(self._format_json)
        t_layout.addWidget(btn_fmt)

        r_layout.addWidget(tool_strip)

        # Tabs: Body | Headers
        self.tabs = QTabWidget()
        self.body_editor = CodeEditorWidget()
        self.body_highlighter = SyntaxHighlighter(self.body_editor.get_document())
        self.headers_editor = CodeEditorWidget()

        self.body_editor.editor.textChanged.connect(self._save_draft_to_current)
        self.headers_editor.editor.textChanged.connect(self._save_draft_to_current)
        self.spin_status.valueChanged.connect(self._save_draft_to_current)

        self.tabs.addTab(self.body_editor, "Payload Body")
        self.tabs.addTab(self.headers_editor, "HTTP Headers")
        r_layout.addWidget(self.tabs, 1)

        splitter.addWidget(right_widget)
        splitter.setStretchFactor(1, 1)
        root_layout.addWidget(splitter, 1)

        # 3. Footer action bar
        footer = QFrame()
        footer.setObjectName("FooterBar")
        footer.setFixedHeight(50)
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(14, 0, 14, 0)
        f_layout.setSpacing(8)

        self.btn_forward_mod = QPushButton("Forward Modified")
        self.btn_forward_mod.setObjectName("PrimaryBtn")
        self.btn_forward_mod.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_forward_mod.clicked.connect(self.forward_modified)
        f_layout.addWidget(self.btn_forward_mod)

        self.btn_forward_orig = QPushButton("Forward Original")
        self.btn_forward_orig.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_forward_orig.clicked.connect(self.forward_original)
        f_layout.addWidget(self.btn_forward_orig)

        self.btn_drop = QPushButton("Drop (403)")
        self.btn_drop.setObjectName("DangerBtn")
        self.btn_drop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_drop.clicked.connect(self.drop_current)
        f_layout.addWidget(self.btn_drop)

        f_layout.addStretch()

        self.btn_disable_rule = QPushButton("Disable Rule & Forward")
        self.btn_disable_rule.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_disable_rule.clicked.connect(self.disable_rule_and_forward)
        f_layout.addWidget(self.btn_disable_rule)

        self.btn_forward_all = QPushButton("Forward All Queued")
        self.btn_forward_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_forward_all.clicked.connect(self.forward_all)
        f_layout.addWidget(self.btn_forward_all)

        root_layout.addWidget(footer)

    def _toggle_topmost(self, checked: bool):
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        if was_visible:
            self.show()

    def _format_headers_text(self, headers_json: str) -> str:
        try:
            data = json.loads(headers_json)
            if isinstance(data, dict):
                return "\n".join(f"{k}: {v}" for k, v in data.items())
        except Exception:
            pass
        return headers_json or ""

    def _parse_headers_text(self, raw: str) -> dict:
        out = {}
        for line in (raw or "").splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                k = k.strip()
                if k:
                    out[k] = v.strip()
        return out

    def _pretty_body(self, body: str) -> str:
        if not body:
            return ""
        stripped = body.strip()
        if stripped.startswith(("{", "[")):
            try:
                return json.dumps(json.loads(body), indent=2, ensure_ascii=False)
            except Exception:
                pass
        return body

    def enqueue_request(self, fid: str, method: str, url: str, headers_json: str, body: str, ctype: str):
        self._enqueue(
            fid=fid,
            kind="request",
            method=method,
            url=url,
            status=200,
            headers_json=headers_json,
            body=body,
            ctype=ctype,
        )

    def enqueue_response(self, fid: str, method: str, url: str, status_code: int, headers_json: str, body: str, ctype: str):
        self._enqueue(
            fid=fid,
            kind="response",
            method=method,
            url=url,
            status=status_code or 200,
            headers_json=headers_json,
            body=body,
            ctype=ctype,
        )

    def _enqueue(self, fid: str, kind: str, method: str, url: str, status: int, headers_json: str, body: str, ctype: str):
        pretty = self._pretty_body(body)
        headers_txt = self._format_headers_text(headers_json)
        self.queue[fid] = {
            "fid": fid,
            "kind": kind,
            "method": method,
            "url": url,
            "status": status,
            "orig_status": status,
            "headers_text": headers_txt,
            "orig_headers_text": headers_txt,
            "body_text": pretty,
            "ctype": ctype,
        }

        short_url = url.split("://", 1)[-1]
        if len(short_url) > 34:
            short_url = short_url[:31] + "..."
        tag = "REQ" if kind == "request" else f"RES {status}"
        item = QListWidgetItem(f"[{tag}] {method} {short_url}")
        item.setData(Qt.ItemDataRole.UserRole, fid)
        item.setToolTip(url)
        self.queue_list.addItem(item)

        if self.current_fid is None:
            self.queue_list.setCurrentItem(item)

        self._update_header_counts()

        # Show without stealing focus from main browser window if not visible yet
        if not self.isVisible():
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self.show()

    def _update_header_counts(self):
        cnt = len(self.queue)
        self.lbl_queue_count.setText(f"Queue: {cnt}")
        if cnt == 0:
            self.current_fid = None
            self.lbl_summary.setText("No paused packets")
            self.hide()

    def _on_queue_selected(self, current: QListWidgetItem, _previous: QListWidgetItem):
        if not current:
            return
        fid = current.data(Qt.ItemDataRole.UserRole)
        entry = self.queue.get(fid)
        if not entry:
            return

        self._switching = True
        self.current_fid = fid
        is_resp = entry["kind"] == "response"

        if is_resp:
            self.badge_kind.setText("RESPONSE")
            self.badge_kind.setStyleSheet(
                "background: rgba(168,85,247,0.18); color: #c084fc; border: 1px solid rgba(168,85,247,0.4);"
                "border-radius: 3px; padding: 2px 7px; font-weight: 700; font-size: 10px; letter-spacing: 0.6px;"
            )
        else:
            self.badge_kind.setText("REQUEST")
            self.badge_kind.setStyleSheet(
                "background: rgba(59,130,246,0.18); color: #60a5fa; border: 1px solid rgba(59,130,246,0.4);"
                "border-radius: 3px; padding: 2px 7px; font-weight: 700; font-size: 10px; letter-spacing: 0.6px;"
            )

        self.lbl_status_code.setVisible(is_resp)
        self.spin_status.setVisible(is_resp)
        self.spin_status.setValue(int(entry["status"]))

        disp_url = entry["url"] if len(entry["url"]) <= 95 else entry["url"][:92] + "..."
        self.lbl_summary.setText(f"{entry['method']}  {disp_url}   ({entry['ctype'] or 'unknown'})")
        self.lbl_summary.setToolTip(entry["url"])

        self.body_editor.set_text(entry["body_text"])
        self.headers_editor.set_text(entry["headers_text"])
        self._switching = False

    def _save_draft_to_current(self):
        if self._switching or not self.current_fid:
            return
        entry = self.queue.get(self.current_fid)
        if not entry:
            return
        entry["body_text"] = self.body_editor.get_text()
        entry["headers_text"] = self.headers_editor.get_text()
        entry["status"] = self.spin_status.value()

    def _apply_inline_smart_replace(self):
        find_str = self.inp_find.text()
        rep_str = self.inp_replace.text()
        if not find_str:
            return
        target_editor = self.body_editor if self.tabs.currentIndex() == 0 else self.headers_editor
        text = target_editor.get_text()
        if not text:
            return
        pattern = re.compile(re.escape(find_str), re.IGNORECASE)
        patched = pattern.sub(lambda m: smart_case_transform(m.group(0), rep_str), text)
        if patched != text:
            target_editor.set_text(patched)

    def _format_json(self):
        raw = self.body_editor.get_text()
        try:
            pretty = json.dumps(json.loads(raw), indent=2, ensure_ascii=False)
            self.body_editor.set_text(pretty)
        except Exception:
            pass

    def _pop_current_ui_item(self, fid: str):
        self.queue.pop(fid, None)
        for idx in range(self.queue_list.count()):
            it = self.queue_list.item(idx)
            if it and it.data(Qt.ItemDataRole.UserRole) == fid:
                self.queue_list.takeItem(idx)
                break
        if self.queue_list.count() > 0:
            self.queue_list.setCurrentRow(0)
        else:
            self._update_header_counts()

    def forward_modified(self):
        if not self.current_fid or self.current_fid not in self.queue:
            return
        self._save_draft_to_current()
        fid = self.current_fid
        entry = self.queue[fid]

        new_headers = None
        if entry["headers_text"] != entry["orig_headers_text"]:
            new_headers = self._parse_headers_text(entry["headers_text"])

        new_status = entry["status"] if (entry["kind"] == "response" and entry["status"] != entry["orig_status"]) else None

        release_intercept(
            fid,
            action="send",
            new_body=entry["body_text"],
            new_headers=new_headers,
            new_status=new_status,
        )
        self._pop_current_ui_item(fid)

    def forward_original(self):
        if not self.current_fid:
            return
        fid = self.current_fid
        release_intercept(fid, action="send", new_body=None)
        self._pop_current_ui_item(fid)

    def drop_current(self):
        if not self.current_fid:
            return
        fid = self.current_fid
        release_intercept(fid, action="block", new_body=None)
        self._pop_current_ui_item(fid)

    def disable_rule_and_forward(self):
        if not self.current_fid or self.current_fid not in self.queue:
            return
        url = self.queue[self.current_fid]["url"]
        for pat in list(INTERCEPT_RULES.keys()):
            if pat == url or match_url_pattern(url, pat):
                del INTERCEPT_RULES[pat]
        self.rules_changed.emit()
        self.forward_all()

    def forward_all(self):
        release_all_intercepts("send")
        self.queue.clear()
        self.queue_list.clear()
        self._update_header_counts()

    def closeEvent(self, event):
        # Closing the intercept window releases all paused packets cleanly so the site never hangs
        if self.queue:
            self.forward_all()
        event.ignore()
        self.hide()
