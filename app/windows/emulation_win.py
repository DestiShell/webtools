import json
import os
import requests
import urllib3
from PyQt6.QtCore import Qt, pyqtSlot, pyqtSignal, QObject, QUrl, QTimer
from PyQt6.QtWidgets import QMainWindow, QVBoxLayout, QWidget, QApplication
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6.QtWebChannel import QWebChannel

from app.paths import get_asset_path
from app.core.proxy_core import (
    INTERCEPT_RULES, COOKIE_RULES, AUTO_PATCH_MASTER, AUTO_PATCH_RULES,
    add_auto_patch_rule, apply_auto_patch_text, save_persisted_rules
)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class NetworkBridge(QObject):
    def __init__(self, main_win):
        super().__init__()
        self.main_win = main_win

    @pyqtSlot()
    def uiLoaded(self):
        self.refresh_all_state()

    @pyqtSlot()
    def clearLogs(self):
        self.main_win.requests_data.clear()
        self.main_win._pending_ui_rows.clear()

    @pyqtSlot(str, result=str)
    def getRequestDetails(self, fid: str) -> str:
        data = self.main_win.requests_data.get(fid)
        if not data:
            return "{}"
        return json.dumps(data, ensure_ascii=False)

    @pyqtSlot(str)
    def openInStudio(self, url: str):
        if url:
            self.main_win.open_in_studio.emit(url)

    @pyqtSlot()
    def openCookieManager(self):
        self.main_win.open_cookie_manager.emit()

    @pyqtSlot()
    def openPathScanner(self):
        self.main_win.open_path_scanner.emit()

    @pyqtSlot(str, result=str)
    def copyCurl(self, fid: str) -> str:
        data = self.main_win.requests_data.get(fid)
        if not data:
            return ""
        url = data["url"]
        method = data["method"]
        headers = data.get("req_headers", {})
        body = data.get("req_body", "")

        parts = [f'curl -X {method} "{url}"']
        for k, v in (headers or {}).items():
            if k.lower() in ("accept-encoding", "content-length"):
                continue
            safe_v = str(v).replace('"', '\\"')
            parts.append(f'-H "{k}: {safe_v}"')
        if body:
            safe_b = body.replace('"', '\\"')
            parts.append(f'--data-raw "{safe_b}"')

        curl_cmd = " ".join(parts)
        QApplication.clipboard().setText(curl_cmd)
        return curl_cmd

    @pyqtSlot(str, str, str, str, bool, result=str)
    def sendCustomRequest(self, method: str, url: str, headers_raw: str, body: str, attach_cookies: bool) -> str:
        try:
            headers = {"X-WebTools-Internal": "1"}
            for line in (headers_raw or "").splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip()] = v.strip()

            if attach_cookies and "cookie" not in {k.lower() for k in headers}:
                if callable(self.main_win.get_cookie_header_fn):
                    ch = self.main_win.get_cookie_header_fn(url)
                    if ch:
                        headers["Cookie"] = ch

            proxies = None
            if callable(self.main_win.is_proxy_enabled_fn) and self.main_win.is_proxy_enabled_fn():
                proxies = {"http": "http://127.0.0.1:8085", "https": "http://127.0.0.1:8085"}
                # Let user test composer through proxy rules if proxy is active
                headers.pop("X-WebTools-Internal", None)

            response = requests.request(
                method,
                url,
                headers=headers,
                data=body.encode("utf-8") if body else None,
                proxies=proxies,
                verify=False,
                timeout=15,
            )

            status_line = f"{response.status_code} {response.reason}"
            resp_headers = "\n".join(f"{k}: {v}" for k, v in response.headers.items())
            try:
                parsed = json.loads(response.text)
                text_body = json.dumps(parsed, indent=2, ensure_ascii=False)
            except Exception:
                text_body = response.text

            return f"HTTP {status_line}\n\n--- Response Headers ---\n{resp_headers}\n\n--- Response Body ---\n{text_body}"
        except Exception as e:
            return f"Request Error: {e}"

    # --- LIVE INTERCEPT & BLOCK RULES ---
    @pyqtSlot(str, str)
    def addInterceptRule(self, url: str, action: str):
        if not url:
            return
        INTERCEPT_RULES[url] = {
            "action": action,
            "enabled": True,
        }
        self.refresh_all_state()

    @pyqtSlot(str)
    def toggleInterceptRule(self, url: str):
        if url in INTERCEPT_RULES:
            INTERCEPT_RULES[url]["enabled"] = not INTERCEPT_RULES[url].get("enabled", True)
            self.refresh_all_state()

    @pyqtSlot(str)
    def removeRule(self, url: str):
        INTERCEPT_RULES.pop(url, None)
        self.refresh_all_state()

    @pyqtSlot()
    def clearRules(self):
        INTERCEPT_RULES.clear()
        self.refresh_all_state()

    # --- SMART AUTO-PATCHER ---
    @pyqtSlot(bool)
    def setAutoPatchMaster(self, enabled: bool):
        AUTO_PATCH_MASTER["enabled"] = bool(enabled)
        save_persisted_rules()
        self.refresh_auto_patch_ui()
        self.main_win.auto_patch_changed.emit()

    @pyqtSlot(str, str, str, str, str, str, str, int)
    def createAutoPatchRule(
        self,
        search: str,
        replace: str,
        mode: str,
        boundary: str,
        scope: str,
        ctype_filter: str,
        url_pattern: str,
        status_override: int,
    ):
        if not search and not status_override:
            return
        add_auto_patch_rule(
            search=search,
            replace=replace,
            mode=mode or "smart_case",
            scope=scope or "both",
            url_pattern=url_pattern or "",
            boundary=boundary or "anywhere",
            ctype_filter=ctype_filter or "all",
            status_override=status_override if status_override > 0 else None,
        )
        self.refresh_auto_patch_ui()
        self.main_win.auto_patch_changed.emit()

    @pyqtSlot(str)
    def toggleAutoPatchRule(self, rule_id: str):
        for r in AUTO_PATCH_RULES:
            if r.get("id") == rule_id:
                r["enabled"] = not r.get("enabled", True)
                break
        save_persisted_rules()
        self.refresh_auto_patch_ui()
        self.main_win.auto_patch_changed.emit()

    @pyqtSlot(str)
    def removeAutoPatchRule(self, rule_id: str):
        AUTO_PATCH_RULES[:] = [r for r in AUTO_PATCH_RULES if r.get("id") != rule_id]
        save_persisted_rules()
        self.refresh_auto_patch_ui()
        self.main_win.auto_patch_changed.emit()

    @pyqtSlot()
    def clearAutoPatchRules(self):
        AUTO_PATCH_RULES.clear()
        save_persisted_rules()
        self.refresh_auto_patch_ui()
        self.main_win.auto_patch_changed.emit()

    @pyqtSlot(str, str, result=str)
    def testAutoPatchSample(self, sample_text: str, sample_url: str) -> str:
        patched, hits = apply_auto_patch_text(
            sample_text, sample_url or "https://example.com/api/test", "response", "application/json"
        )
        return json.dumps({"patched": patched, "hits": hits}, ensure_ascii=False)

    # --- COOKIE WIRE RULES ---
    @pyqtSlot(str, str)
    def addCookieUrlRule(self, url: str, cookie: str):
        if not url:
            return
        COOKIE_RULES["url_rules"][url] = cookie
        save_persisted_rules()
        self.refresh_all_state()

    @pyqtSlot(str, str)
    def addCookieReplaceRule(self, search_str: str, replace_str: str):
        if not search_str:
            return
        COOKIE_RULES["replace_rules"].append({"search": search_str, "replace": replace_str})
        save_persisted_rules()
        self.refresh_all_state()

    @pyqtSlot(str)
    def removeCookieUrlRule(self, url: str):
        COOKIE_RULES["url_rules"].pop(url, None)
        save_persisted_rules()
        self.refresh_all_state()

    @pyqtSlot(int)
    def removeCookieReplaceRule(self, index: int):
        rules = COOKIE_RULES.get("replace_rules", [])
        if 0 <= index < len(rules):
            rules.pop(index)
            save_persisted_rules()
            self.refresh_all_state()

    @pyqtSlot()
    def clearCookieRules(self):
        COOKIE_RULES["url_rules"].clear()
        COOKIE_RULES["replace_rules"].clear()
        save_persisted_rules()
        self.refresh_all_state()

    def refresh_auto_patch_ui(self):
        payload = json.dumps({
            "master": AUTO_PATCH_MASTER.get("enabled", True),
            "rules": AUTO_PATCH_RULES,
        }, ensure_ascii=False)
        self.main_win.webview.page().runJavaScript(f"window.syncAutoPatch && window.syncAutoPatch({json.dumps(payload)});")

    def refresh_all_state(self):
        rules_payload = json.dumps(INTERCEPT_RULES, ensure_ascii=False)
        cookie_payload = json.dumps(COOKIE_RULES, ensure_ascii=False)
        self.main_win.webview.page().runJavaScript(f"window.updateRulesList && window.updateRulesList({json.dumps(rules_payload)});")
        self.main_win.webview.page().runJavaScript(f"window.updateCookieRulesList && window.updateCookieRulesList({json.dumps(cookie_payload)});")
        self.refresh_auto_patch_ui()


class EmulationWindow(QMainWindow):
    open_in_studio = pyqtSignal(str)
    open_cookie_manager = pyqtSignal()
    open_path_scanner = pyqtSignal()
    auto_patch_changed = pyqtSignal()

    def __init__(self, ui_path=None, get_cookie_header_fn=None, is_proxy_enabled_fn=None):
        super().__init__()
        self.setWindowTitle("WebTools — Network Suite & Smart Auto-Patcher")
        self.resize(1300, 800)
        self.requests_data = {}
        self._pending_ui_rows = []
        self.get_cookie_header_fn = get_cookie_header_fn
        self.is_proxy_enabled_fn = is_proxy_enabled_fn

        self.setStyleSheet("QMainWindow { background-color: #0b0d11; }")

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)

        self.webview = QWebEngineView()
        self.webview.page().setBackgroundColor(Qt.GlobalColor.black)
        self.webview.settings().setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)

        self.channel = QWebChannel()
        self.bridge = NetworkBridge(self)
        self.channel.registerObject("bridge", self.bridge)
        self.webview.page().setWebChannel(self.channel)

        if not ui_path:
            ui_path = get_asset_path("network_ui.html")
        self.webview.setUrl(QUrl.fromLocalFile(ui_path))
        layout.addWidget(self.webview)

        # Batch incoming traffic rows every 90ms so heavy pages never stutter
        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(90)
        self._flush_timer.timeout.connect(self._flush_pending_rows)
        self._flush_timer.start()

    def focus_tab(self, tab_id: str):
        self.show()
        self.raise_()
        self.activateWindow()
        self.webview.page().runJavaScript(f"window.activateNamedTab && window.activateNamedTab('{tab_id}');")

    def add_network_log(
        self,
        fid: str,
        method: str,
        url: str,
        status: str,
        ctype: str,
        req_headers: dict,
        req_body: str = "",
        resp_headers: dict = None,
        resp_body: str = "",
        tags: list = None,
    ):
        u_clean = url.split("?", 1)[0].lower()
        if u_clean.endswith((".woff", ".woff2", ".ttf", ".otf", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico")):
            return

        tags = tags or []
        self.requests_data[fid] = {
            "fid": fid,
            "method": method,
            "url": url,
            "status": str(status),
            "ctype": str(ctype),
            "req_headers": req_headers or {},
            "req_body": req_body or "",
            "resp_headers": resp_headers or {},
            "resp_body": resp_body or "",
            "tags": tags,
        }

        # Keep memory bounded
        if len(self.requests_data) > 600:
            oldest = next(iter(self.requests_data))
            if oldest != fid:
                self.requests_data.pop(oldest, None)

        self._pending_ui_rows.append({
            "fid": fid,
            "method": method,
            "url": url,
            "status": str(status),
            "ctype": str(ctype),
            "size": len(resp_body or ""),
            "tags": tags,
        })

    def _flush_pending_rows(self):
        if not self._pending_ui_rows:
            return
        batch = self._pending_ui_rows[:60]
        del self._pending_ui_rows[:60]
        payload = json.dumps(batch, ensure_ascii=False)
        self.webview.page().runJavaScript(f"window.addRequestsBatch && window.addRequestsBatch({payload});")
