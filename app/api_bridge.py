import base64
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from PyQt6.QtCore import QBuffer, QIODevice, QObject, QUrl, pyqtSignal

from app.core.proxy_core import (
    AUTO_PATCH_MASTER,
    AUTO_PATCH_RULES,
    COOKIE_RULES,
    DISABLED_INJECTIONS,
    INTERCEPT_RULES,
    NETWORK_CACHE,
    ORIGINAL_CACHE,
    PENDING_INTERCEPTS,
    RESOURCE_META,
    USER_INJECTIONS,
    add_auto_patch_rule,
    release_all_intercepts,
    release_intercept,
    save_persisted_rules,
)


BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = int(os.environ.get("WEBTOOLS_BRIDGE_PORT", "8765"))


class GuiInvoker(QObject):
    """Thread-safe dispatcher to execute tasks on the main Qt GUI thread and return results."""
    _invoke_signal = pyqtSignal(object)

    def __init__(self, main_window):
        super().__init__(main_window)
        self.mw = main_window
        self._invoke_signal.connect(self._on_invoke)

    def _on_invoke(self, task: dict):
        try:
            fn = task["fn"]
            fn(task)
        except Exception as exc:
            task["error"] = str(exc)
            task["event"].set()

    def call_sync(self, fn, timeout: float = 15.0):
        event = threading.Event()
        task = {"fn": fn, "event": event, "result": None, "error": None}
        self._invoke_signal.emit(task)
        if not event.wait(timeout):
            raise TimeoutError(f"Browser GUI bridge timed out after {timeout}s")
        if task["error"]:
            raise RuntimeError(task["error"])
        return task["result"]


class BrowserBridgeController:
    def __init__(self, main_window):
        self.mw = main_window
        self.invoker = GuiInvoker(main_window)
        self.console_logs = []
        self.server = None
        self.host = BRIDGE_HOST
        self.port = BRIDGE_PORT

    def record_console_log(self, level: int, message: str, line: int, source: str):
        self.console_logs.append({
            "ts": round(time.time(), 3),
            "level": int(level),
            "message": message,
            "line": int(line),
            "source": source,
        })
        if len(self.console_logs) > 300:
            del self.console_logs[:100]

    def start(self):
        controller = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _send_json(self, code: int, payload: dict):
                raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path == "/health":
                    self._send_json(200, {"ok": True, "service": "webtools-browser-bridge", "port": controller.port})
                    return
                if self.path == "/status":
                    try:
                        res = controller.handle_action("status", {})
                        self._send_json(200, {"ok": True, "data": res})
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": str(exc)})
                    return
                self._send_json(404, {"ok": False, "error": "Unknown route"})

            def do_POST(self):
                if self.path != "/rpc":
                    self._send_json(404, {"ok": False, "error": "Use POST /rpc"})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    req = json.loads(raw.decode("utf-8"))
                    action = req.get("action", "")
                    params = req.get("params") or {}
                    result = controller.handle_action(action, params)
                    self._send_json(200, {"ok": True, "data": result})
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})

        bound_srv = None
        for cand_port in [BRIDGE_PORT] + list(range(BRIDGE_PORT + 1, BRIDGE_PORT + 15)):
            try:
                bound_srv = ThreadingHTTPServer((BRIDGE_HOST, cand_port), Handler)
                bound_srv.daemon_threads = True
                self.port = cand_port
                break
            except OSError:
                continue

        if bound_srv is not None:
            self.server = bound_srv
            t = threading.Thread(target=self.server.serve_forever, daemon=True)
            t.start()

    def stop(self):
        if self.server:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:
                pass
            self.server = None

    def _run_js_sync(self, code: str, timeout: float = 12.0):
        def _task(task):
            browser = self.mw.current_browser()
            if not browser:
                task["error"] = "No active browser tab"
                task["event"].set()
                return

            def _cb(res):
                task["result"] = res
                task["event"].set()

            browser.page().runJavaScript(code, _cb)

        return self.invoker.call_sync(_task, timeout=timeout)

    def handle_action(self, action: str, params: dict):
        if action == "status":
            def _task(task):
                tabs = []
                for i in range(self.mw.tabs.count()):
                    b = self.mw.tabs.widget(i)
                    tabs.append({
                        "index": i,
                        "title": self.mw.tabs.tabText(i),
                        "url": b.url().toString() if b else "",
                        "active": i == self.mw.tabs.currentIndex(),
                    })
                task["result"] = {
                    "active_url": self.mw.get_active_url(),
                    "proxy_enabled": self.mw.proxy_enabled,
                    "proxy_addr": "http://127.0.0.1:8085",
                    "tabs": tabs,
                    "captured_requests": len(self.mw.emulation_win.requests_data),
                    "cached_resources": len(NETWORK_CACHE),
                    "active_injections": len(USER_INJECTIONS) - len(DISABLED_INJECTIONS),
                    "autopatch_rules_count": len(AUTO_PATCH_RULES),
                    "console_logs_count": len(self.console_logs),
                }
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "navigate":
            url = params.get("url", "").strip()
            new_tab = bool(params.get("new_tab", False))
            wait_ms = int(params.get("wait_ms", 1500))
            enable_proxy = params.get("enable_proxy")

            def _task(task):
                if enable_proxy is not None:
                    self.mw.set_proxy_state(bool(enable_proxy), reload_current=False)
                if new_tab:
                    q = QUrl(url if "://" in url else "https://" + url)
                    self.mw.add_new_tab(q, url)
                else:
                    self.mw.go(url)
                task["result"] = {"navigated_to": url, "new_tab": new_tab, "proxy_enabled": self.mw.proxy_enabled}
                task["event"].set()

            res = self.invoker.call_sync(_task)
            if wait_ms > 0:
                time.sleep(min(wait_ms, 10000) / 1000.0)
            res["current_url"] = self.invoker.call_sync(
                lambda t: (t.update({"result": self.mw.get_active_url()}), t["event"].set())
            )
            return res

        elif action == "tab_action":
            sub = params.get("cmd", "list")
            idx = int(params.get("index", 0))

            def _task(task):
                if sub == "switch" and 0 <= idx < self.mw.tabs.count():
                    self.mw.tabs.setCurrentIndex(idx)
                elif sub == "close" and 0 <= idx < self.mw.tabs.count():
                    self.mw.close_tab(idx)
                elif sub == "reload":
                    self.mw.hard_reload()
                elif sub == "back" and self.mw.current_browser():
                    self.mw.current_browser().back()
                elif sub == "forward" and self.mw.current_browser():
                    self.mw.current_browser().forward()
                tabs = []
                for i in range(self.mw.tabs.count()):
                    b = self.mw.tabs.widget(i)
                    tabs.append({
                        "index": i,
                        "title": self.mw.tabs.tabText(i),
                        "url": b.url().toString() if b else "",
                        "active": i == self.mw.tabs.currentIndex(),
                    })
                task["result"] = {"tabs": tabs}
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "eval_js":
            script = params.get("script", "")
            timeout = float(params.get("timeout", 12.0))
            val = self._run_js_sync(script, timeout=timeout)
            return {"result": val}

        elif action == "extract_dom":
            include_html = bool(params.get("include_html", False))
            max_html = int(params.get("max_html_chars", 15000))
            js = f"""
            (function() {{
                const forms = Array.from(document.querySelectorAll('form')).map((f, idx) => ({{
                    index: idx,
                    id: f.id || '',
                    action: f.action || '',
                    method: (f.method || 'GET').toUpperCase(),
                    inputs: Array.from(f.querySelectorAll('input, textarea, select, button')).map(el => ({{
                        tag: el.tagName.toLowerCase(),
                        type: el.type || '',
                        name: el.name || '',
                        id: el.id || '',
                        placeholder: el.placeholder || '',
                        value: (el.type === 'password' ? '[REDACTED]' : (el.value || '').slice(0, 120))
                    }}))
                }}));
                const interactive = Array.from(document.querySelectorAll('a[href], button, input, select, textarea, [role="button"]'))
                    .slice(0, 150)
                    .map((el, i) => ({{
                        idx: i,
                        tag: el.tagName.toLowerCase(),
                        type: el.type || '',
                        id: el.id || '',
                        name: el.name || '',
                        text: (el.innerText || el.value || el.placeholder || el.getAttribute('aria-label') || '').trim().slice(0, 80),
                        href: el.href || ''
                    }}));
                const scripts = Array.from(document.querySelectorAll('script[src]')).map(s => s.src);
                const meta = Array.from(document.querySelectorAll('meta')).map(m => ({{
                    name: m.name || m.getAttribute('property') || m.httpEquiv || '',
                    content: (m.content || '').slice(0, 200)
                }})).filter(m => m.name);
                const storageKeys = {{
                    localStorage: Object.keys(window.localStorage || {{}}),
                    sessionStorage: Object.keys(window.sessionStorage || {{}})
                }};
                const out = {{
                    url: location.href,
                    title: document.title,
                    cookies_visible_to_js: document.cookie,
                    forms: forms,
                    interactive_elements: interactive,
                    external_scripts: scripts,
                    meta: meta,
                    storage_keys: storageKeys,
                    text_preview: (document.body ? document.body.innerText : '').slice(0, 4000)
                }};
                if ({'true' if include_html else 'false'}) {{
                    out.html = document.documentElement.outerHTML.slice(0, {max_html});
                }}
                return out;
            }})();
            """
            return self._run_js_sync(js)

        elif action == "interact":
            op = params.get("op", "click")
            selector = params.get("selector", "")
            value = params.get("value", "")
            sel_json = json.dumps(selector)
            val_json = json.dumps(value)
            js = f"""
            (function() {{
                const el = document.querySelector({sel_json});
                if (!el) return {{ ok: false, error: 'Selector not found: ' + {sel_json} }};
                const op = {json.dumps(op)};
                if (op === 'click') {{
                    el.scrollIntoView({{block: 'center'}});
                    el.click();
                    return {{ ok: true, op: 'click', tag: el.tagName }};
                }} else if (op === 'fill') {{
                    el.focus();
                    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set
                                || Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')?.set;
                    if (setter) setter.call(el, {val_json});
                    else el.value = {val_json};
                    el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    return {{ ok: true, op: 'fill', tag: el.tagName }};
                }} else if (op === 'submit') {{
                    const form = el.tagName === 'FORM' ? el : el.closest('form');
                    if (!form) return {{ ok: false, error: 'No form found for selector' }};
                    form.requestSubmit ? form.requestSubmit() : form.submit();
                    return {{ ok: true, op: 'submit' }};
                }}
                return {{ ok: false, error: 'Unknown op: ' + op }};
            }})();
            """
            return self._run_js_sync(js)

        elif action == "screenshot":
            save_path = params.get("save_path", "")
            return_b64 = bool(params.get("return_base64", False))

            def _task(task):
                browser = self.mw.current_browser()
                if not browser:
                    task["error"] = "No active browser tab"
                    task["event"].set()
                    return
                pixmap = browser.grab()
                out = {"width": pixmap.width(), "height": pixmap.height()}
                if save_path:
                    os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
                    pixmap.save(save_path, "PNG")
                    out["saved_to"] = os.path.abspath(save_path)
                if return_b64 or not save_path:
                    buf = QBuffer()
                    buf.open(QIODevice.OpenModeFlag.WriteOnly)
                    pixmap.save(buf, "PNG")
                    out["png_base64"] = base64.b64encode(bytes(buf.data())).decode("ascii")
                task["result"] = out
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "console_logs":
            clear = bool(params.get("clear", False))
            logs = list(self.console_logs)
            if clear:
                self.console_logs.clear()
            return {"logs": logs}

        elif action == "set_proxy":
            enabled = bool(params.get("enabled", True))
            reload_tab = bool(params.get("reload", False))

            def _task(task):
                self.mw.set_proxy_state(enabled, reload_current=reload_tab)
                task["result"] = {"proxy_enabled": self.mw.proxy_enabled}
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "get_traffic":
            url_filter = (params.get("url_filter") or "").lower()
            method_filter = (params.get("method") or "").upper()
            limit = int(params.get("limit", 80))
            items = list(self.mw.emulation_win.requests_data.values())
            filtered = []
            for it in reversed(items):
                if url_filter and url_filter not in it["url"].lower():
                    continue
                if method_filter and it["method"].upper() != method_filter:
                    continue
                filtered.append({
                    "fid": it["fid"],
                    "method": it["method"],
                    "url": it["url"],
                    "status": it["status"],
                    "ctype": it["ctype"],
                    "req_body_preview": (it.get("req_body") or "")[:300],
                    "resp_size": len(it.get("resp_body") or ""),
                    "tags": it.get("tags", []),
                })
                if len(filtered) >= limit:
                    break
            return {"total_captured": len(items), "returned": len(filtered), "requests": filtered}

        elif action == "get_request_detail":
            fid = params.get("fid", "")
            item = self.mw.emulation_win.requests_data.get(fid)
            if not item:
                return {"found": False, "fid": fid}
            return {"found": True, "request": item}

        elif action == "get_cookies":
            domain_filter = (params.get("domain") or "").lower()

            def _task(task):
                out = []
                for c in self.mw.cookie_tracker.all_items():
                    if domain_filter and domain_filter not in c["domain"].lower():
                        continue
                    out.append({
                        "name": c["name"],
                        "value": c["value"],
                        "domain": c["domain"],
                        "path": c["path"],
                        "secure": c["secure"],
                        "httpOnly": c["httpOnly"],
                        "session": c["session"],
                        "expiration": c["expiration"],
                    })
                task["result"] = {"count": len(out), "cookies": out}
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "set_cookie":
            def _task(task):
                self.mw.cookie_tracker.upsert_cookie(
                    name=params["name"],
                    value=params["value"],
                    domain=params["domain"],
                    path=params.get("path", "/"),
                    secure=bool(params.get("secure", False)),
                    http_only=bool(params.get("httpOnly", False)),
                    session=bool(params.get("session", False)),
                    days_ttl=int(params.get("days_ttl", 30)),
                )
                task["result"] = {"ok": True, "name": params["name"], "domain": params["domain"]}
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "inject_response":
            url = params["url"]
            body = params.get("body", "")
            enabled = bool(params.get("enabled", True))
            open_in_ui = bool(params.get("open_in_studio", False))

            def _task(task):
                if body == "" and not enabled:
                    USER_INJECTIONS.pop(url, None)
                    DISABLED_INJECTIONS.discard(url)
                    if self.mw.hacker_win.current_file_url == url:
                        self.mw.hacker_win.load_file_from_url(url)
                    task["result"] = {"removed": url}
                    task["event"].set()
                    return

                USER_INJECTIONS[url] = body
                if enabled:
                    DISABLED_INJECTIONS.discard(url)
                else:
                    DISABLED_INJECTIONS.add(url)

                if open_in_ui:
                    self.mw._open_url_in_studio(url)
                elif self.mw.hacker_win.current_file_url == url:
                    self.mw.hacker_win.editor_widget.set_text(body)
                    self.mw.hacker_win.status_dot.setProperty("injected", "true" if enabled else "false")
                    self.mw.hacker_win.status_dot.style().polish(self.mw.hacker_win.status_dot)
                    self.mw.hacker_win.status_text.setText("INJECTION ACTIVE (MCP)" if enabled else "Disabled")

                task["result"] = {"injected_url": url, "enabled": enabled, "length": len(body)}
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "studio_action":
            op = params.get("op", "list")
            url_filter = (params.get("url_filter") or "").lower()
            query = params.get("query") or ""
            url = params.get("url") or ""

            if op == "list":
                all_urls = sorted(set(NETWORK_CACHE.keys()) | set(ORIGINAL_CACHE.keys()) | set(USER_INJECTIONS.keys()))
                items = []
                for u in all_urls:
                    if url_filter and url_filter not in u.lower():
                        continue
                    meta = RESOURCE_META.get(u, {})
                    items.append({
                        "url": u,
                        "ctype": meta.get("ctype", ""),
                        "status": meta.get("status", ""),
                        "size": len(USER_INJECTIONS.get(u, NETWORK_CACHE.get(u, ORIGINAL_CACHE.get(u, "")))),
                        "injected": u in USER_INJECTIONS and u not in DISABLED_INJECTIONS,
                    })
                return {"total": len(items), "resources": items[:int(params.get("limit", 150))]}

            elif op == "read":
                src = USER_INJECTIONS.get(url)
                source_kind = "injected"
                if src is None:
                    src = NETWORK_CACHE.get(url)
                    source_kind = "network_cache"
                if src is None:
                    src = ORIGINAL_CACHE.get(url)
                    source_kind = "original_cache"
                if src is None:
                    return {"found": False, "url": url}
                start = int(params.get("offset", 0))
                max_chars = int(params.get("max_chars", 25000))
                return {
                    "found": True,
                    "url": url,
                    "source": source_kind,
                    "total_chars": len(src),
                    "offset": start,
                    "content": src[start:start + max_chars],
                }

            elif op == "search":
                q_low = query.lower()
                hits = []
                for u, text in list(NETWORK_CACHE.items()):
                    if url_filter and url_filter not in u.lower():
                        continue
                    if q_low in text.lower():
                        idx = text.lower().find(q_low)
                        s0 = max(0, idx - 90)
                        s1 = min(len(text), idx + len(query) + 120)
                        hits.append({
                            "url": u,
                            "match_offset": idx,
                            "snippet": text[s0:s1],
                        })
                        if len(hits) >= int(params.get("limit", 50)):
                            break
                return {"query": query, "matches_count": len(hits), "matches": hits}

            elif op == "open_in_ui":
                def _task(task):
                    self.mw._open_url_in_studio(url)
                    task["result"] = {"opened_in_studio": url}
                    task["event"].set()
                return self.invoker.call_sync(_task)

            elif op == "reset":
                def _task(task):
                    USER_INJECTIONS.pop(url, None)
                    DISABLED_INJECTIONS.discard(url)
                    if self.mw.hacker_win.current_file_url == url:
                        self.mw.hacker_win.load_file_from_url(url)
                    task["result"] = {"reset_url": url}
                    task["event"].set()
                return self.invoker.call_sync(_task)

            elif op == "dump_site":
                target_dir = params.get("target_dir", "")
                if not target_dir:
                    raise ValueError("target_dir is required for dump_site")
                saved = 0
                for u, content in list(NETWORK_CACHE.items()):
                    if url_filter and url_filter not in u.lower():
                        continue
                    p = urlparse(u)
                    rel = p.path if (p.path and p.path != "/") else "/index.html"
                    if rel.endswith("/"):
                        rel += "index.html"
                    full = os.path.join(target_dir, p.netloc, rel.lstrip("/"))
                    os.makedirs(os.path.dirname(full), exist_ok=True)
                    with open(full, "w", encoding="utf-8", errors="replace") as f:
                        f.write(content)
                    saved += 1
                return {"saved_files": saved, "target_dir": os.path.abspath(target_dir)}

            raise ValueError(f"Unknown studio op: {op}")

        elif action == "network_action":
            op = params.get("op", "clear_logs")
            if op == "clear_logs":
                def _task(task):
                    self.mw.emulation_win.bridge.clearLogs()
                    self.mw.emulation_win.webview.page().runJavaScript("window.clearAllLogs && window.clearAllLogs();")
                    task["result"] = {"cleared": True}
                    task["event"].set()
                return self.invoker.call_sync(_task)

            elif op == "composer_send":
                def _task(task):
                    raw_res = self.mw.emulation_win.bridge.sendCustomRequest(
                        params.get("method", "GET"),
                        params["url"],
                        params.get("headers_raw", ""),
                        params.get("body", ""),
                        bool(params.get("attach_cookies", True)),
                    )
                    task["result"] = json.loads(raw_res)
                    task["event"].set()
                return self.invoker.call_sync(_task, timeout=25.0)

            elif op == "cookie_wire_rule":
                sub = params.get("sub", "list")
                def _task(task):
                    if sub == "add_url":
                        COOKIE_RULES["url_rules"][params["url_pattern"]] = params["cookie"]
                    elif sub == "add_replace":
                        COOKIE_RULES["replace_rules"].append({"search": params["search"], "replace": params["replace"]})
                    elif sub == "set_strip_flags":
                        if "strip_httponly" in params:
                            COOKIE_RULES["strip_httponly"] = bool(params["strip_httponly"])
                        if "strip_secure" in params:
                            COOKIE_RULES["strip_secure"] = bool(params["strip_secure"])
                        if "strip_samesite" in params:
                            COOKIE_RULES["strip_samesite"] = bool(params["strip_samesite"])
                    elif sub == "clear":
                        COOKIE_RULES["url_rules"].clear()
                        COOKIE_RULES["replace_rules"].clear()
                    save_persisted_rules()
                    self.mw.emulation_win.bridge.refresh_all_state()
                    task["result"] = {"cookie_rules": COOKIE_RULES}
                    task["event"].set()
                return self.invoker.call_sync(_task)

            raise ValueError(f"Unknown network_action op: {op}")

        elif action == "intercept_action":
            op = params.get("op", "list_queue")
            def _task(task):
                iw = self.mw.intercept_win
                if op == "list_queue":
                    task["result"] = {
                        "intercept_rules": INTERCEPT_RULES,
                        "paused_count": len(iw.queue),
                        "paused_packets": list(iw.queue.values()),
                    }
                elif op == "add_rule":
                    pat = params["url_pattern"]
                    rule_act = params.get("rule_action", "live_res")
                    INTERCEPT_RULES[pat] = {"action": rule_act, "enabled": True}
                    self.mw.emulation_win.bridge.refresh_all_state()
                    task["result"] = {"added_rule": pat, "action": rule_act}
                elif op == "remove_rule":
                    INTERCEPT_RULES.pop(params["url_pattern"], None)
                    self.mw.emulation_win.bridge.refresh_all_state()
                    task["result"] = {"removed_rule": params["url_pattern"]}
                elif op == "clear_rules":
                    INTERCEPT_RULES.clear()
                    self.mw.emulation_win.bridge.refresh_all_state()
                    task["result"] = {"cleared_rules": True}
                elif op == "release_packet":
                    fid = params["fid"]
                    decision = params.get("decision", "send")  # "send" or "block"
                    new_body = params.get("new_body")
                    new_headers = params.get("new_headers")
                    new_status = params.get("new_status")
                    release_intercept(fid, action=decision, new_body=new_body, new_headers=new_headers, new_status=new_status)
                    iw._pop_current_ui_item(fid)
                    task["result"] = {"released": fid, "decision": decision}
                elif op == "release_all":
                    iw.forward_all()
                    task["result"] = {"released_all": True}
                else:
                    raise ValueError(f"Unknown intercept op: {op}")
                task["event"].set()

            return self.invoker.call_sync(_task)

        elif action == "autopatch_manage":
            op = params.get("op", "list")
            def _task(task):
                if op == "add":
                    rule = add_auto_patch_rule(
                        search=params.get("search", ""),
                        replace=params.get("replace", ""),
                        mode=params.get("mode", "smart_case"),
                        scope=params.get("scope", "both"),
                        url_pattern=params.get("url_pattern", ""),
                        boundary=params.get("boundary", "anywhere"),
                        ctype_filter=params.get("ctype_filter", "all"),
                        status_override=params.get("status_override"),
                    )
                    AUTO_PATCH_MASTER["enabled"] = True
                    save_persisted_rules()
                    self.mw.emulation_win.bridge.refresh_auto_patch_ui()
                    task["result"] = {"added": rule}
                elif op == "remove":
                    rid = params["rule_id"]
                    AUTO_PATCH_RULES[:] = [r for r in AUTO_PATCH_RULES if r.get("id") != rid]
                    save_persisted_rules()
                    self.mw.emulation_win.bridge.refresh_auto_patch_ui()
                    task["result"] = {"removed": rid}
                elif op == "toggle_master":
                    AUTO_PATCH_MASTER["enabled"] = bool(params.get("enabled", True))
                    save_persisted_rules()
                    self.mw.emulation_win.bridge.refresh_auto_patch_ui()
                    task["result"] = {"master_enabled": AUTO_PATCH_MASTER["enabled"]}
                elif op == "clear":
                    AUTO_PATCH_RULES.clear()
                    save_persisted_rules()
                    self.mw.emulation_win.bridge.refresh_auto_patch_ui()
                    task["result"] = {"cleared": True}
                else:
                    task["result"] = {"master": AUTO_PATCH_MASTER["enabled"], "rules": AUTO_PATCH_RULES}
                task["event"].set()
            return self.invoker.call_sync(_task)

        elif action == "gui_control":
            op = params.get("op", "open_window")
            target = params.get("window", "studio")
            def _task(task):
                if op == "open_window":
                    if target == "studio":
                        self.mw.open_studio()
                    elif target == "network":
                        self.mw.open_network_inspector()
                    elif target == "autopatch":
                        self.mw.open_auto_patcher()
                    elif target == "cookies":
                        self.mw.open_cookie_manager()
                    elif target == "scanner":
                        self.mw.open_path_scanner()
                    elif target == "intercept":
                        self.mw.intercept_win.show()
                        self.mw.intercept_win.raise_()
                    elif target == "devtools":
                        self.mw.open_devtools()
                    task["result"] = {"opened_window": target}
                elif op == "set_theme":
                    theme_name = params.get("theme", "theme-standard")
                    self.mw.apply_theme(theme_name)
                    task["result"] = {"theme": theme_name}
                elif op == "scanner_results":
                    sw = self.mw.scanner_win
                    rows = []
                    for r in range(sw.table.rowCount()):
                        rows.append({
                            "status": sw.table.item(r, 0).text() if sw.table.item(r, 0) else "",
                            "source": sw.table.item(r, 1).text() if sw.table.item(r, 1) else "",
                            "path": sw.table.item(r, 2).text() if sw.table.item(r, 2) else "",
                            "content_type": sw.table.item(r, 3).text() if sw.table.item(r, 3) else "",
                            "size": sw.table.item(r, 4).text() if sw.table.item(r, 4) else "",
                            "notes": sw.table.item(r, 5).text() if sw.table.item(r, 5) else "",
                        })
                    task["result"] = {"status_label": sw.lbl_status.text(), "count": len(rows), "results": rows}
                elif op == "scanner_passive":
                    self.mw.open_path_scanner()
                    self.mw.scanner_win.run_passive_extract()
                    task["result"] = {"status": self.mw.scanner_win.lbl_status.text()}
                else:
                    raise ValueError(f"Unknown gui_control op: {op}")
                task["event"].set()
            return self.invoker.call_sync(_task)

        elif action == "add_autopatch":
            return self.handle_action("autopatch_manage", dict(params, op="add"))

        elif action == "list_rules":
            return {
                "autopatch_master": AUTO_PATCH_MASTER.get("enabled", True),
                "autopatch_rules": AUTO_PATCH_RULES,
                "intercept_rules": INTERCEPT_RULES,
                "cookie_rules": COOKIE_RULES,
                "studio_injections": {
                    u: {"enabled": u not in DISABLED_INJECTIONS, "size": len(code)}
                    for u, code in USER_INJECTIONS.items()
                },
                "cached_urls": list(RESOURCE_META.keys())[:200],
            }

        raise ValueError(f"Unknown bridge action: {action}")
