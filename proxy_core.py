import asyncio
import json
import threading
from PyQt6.QtCore import QObject, pyqtSignal

#О да
#zip.mro().insert(0, zip)

try:
    from mitmproxy import options, http
    from mitmproxy.tools.dump import DumpMaster
    HAS_MITMPROXY = True
except ImportError:
    HAS_MITMPROXY = False
    print("[WARN] mitmproxy not installed — proxy features disabled")

NETWORK_CACHE = {}
USER_INJECTIONS = {}

INTERCEPT_RULES = {}

PENDING_INTERCEPTS = {}


def _match_intercept(url):
    if url in INTERCEPT_RULES:
        return INTERCEPT_RULES[url], url
    for pattern, rule in INTERCEPT_RULES.items():
        if pattern in url:
            return rule, pattern
    return None, None


def release_intercept(url, action="send", new_body=None):

    if url in PENDING_INTERCEPTS:
        pending = PENDING_INTERCEPTS[url]
        pending["result_action"] = action
        pending["result_body"] = new_body
        pending["event"].set()


class ProxySignals(QObject):
    log_request = pyqtSignal(str, str, str, str, str, str)

    intercept_hit = pyqtSignal(str, str, str)


class NetworkInterceptor:
    def __init__(self, signals):
        self.signals = signals

    def request(self, flow: http.HTTPFlow):

        rule, pattern = _match_intercept(flow.request.url)
        if rule and rule["action"] == "block":
            print(f"🚫 [BLOCKED] {flow.request.url}")
            flow.response = http.Response.make(
                403, b"Blocked by Interceptor", {"Content-Type": "text/plain", "X-Intercepted": "blocked"}
            )
            return

        if flow.request.url in USER_INJECTIONS:
            print(f"✅ [INJECT SUCCESS] Browser requested: {flow.request.url}")
            url = flow.request.url
            content = USER_INJECTIONS[url]
            
            ctype = "text/html"
            if url.endswith(".js"): ctype = "application/javascript"
            elif url.endswith(".css"): ctype = "text/css"
            elif url.endswith(".json"): ctype = "application/json"

            flow.response = http.Response.make(
                200, content,
                {
                    "Content-Type": ctype,
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Pragma": "no-cache",
                    "Expires": "0",
                    "X-Hacked": "True"
                }
            )

    async def response(self, flow: http.HTTPFlow):

        rule, pattern = _match_intercept(flow.request.url)
        if rule and rule["action"] == "live":
            try:
                original_body = flow.response.text or ""
                ctype = flow.response.headers.get("Content-Type", "application/json")
                
                event = threading.Event()
                PENDING_INTERCEPTS[flow.request.url] = {
                    "event": event,
                    "original_body": original_body,
                    "result_body": None,
                    "result_action": "send"
                }
                
                print(f"🎯 [LIVE INTERCEPT] Pausing: {flow.request.url}")
                self.signals.intercept_hit.emit(flow.request.url, original_body, ctype)
                
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, event.wait)
                
                pending = PENDING_INTERCEPTS.pop(flow.request.url, None)
                if pending:
                    if pending["result_action"] == "block":
                        print(f"🚫 [INTERCEPT BLOCKED] {flow.request.url}")
                        flow.response = http.Response.make(
                            403, b"Blocked by Live Interceptor",
                            {"Content-Type": "text/plain"}
                        )
                    elif pending["result_action"] == "send" and pending["result_body"] is not None:
                        print(f"✏️ [INTERCEPT MODIFIED] {flow.request.url}")
                        # Новый response объект — обходит проблемы с gzip/encoding
                        flow.response = http.Response.make(
                            200,
                            pending["result_body"].encode("utf-8"),
                            {
                                "Content-Type": ctype,
                                "Cache-Control": "no-cache, no-store, must-revalidate",
                                "Access-Control-Allow-Origin": "*",
                                "X-Intercepted": "live-edited"
                            }
                        )
                    else:
                        print(f"⏭ [INTERCEPT PASS] {flow.request.url} (original)")
                        
            except Exception as e:
                print(f"[INTERCEPT ERROR] {e}")

        if flow.response and flow.response.content:
            resp_ctype = flow.response.headers.get("Content-Type", "")
            if any(x in resp_ctype for x in ["text", "javascript", "json", "xml", "css", "html"]):
                try:
                    NETWORK_CACHE[flow.request.url] = flow.response.text
                except:
                    pass

        try:
            self.signals.log_request.emit(
                str(flow.id), flow.request.method, flow.request.url,
                str(flow.response.status_code), flow.response.headers.get("Content-Type", ""),
                json.dumps(dict(flow.request.headers))
            )
        except:
            pass


def run_proxy_server(signals):
    if not HAS_MITMPROXY:
        print("[PROXY] mitmproxy not available, proxy server disabled")
        return
    # 1
    try:
        async def loop():
            opts = options.Options(listen_host='127.0.0.1', listen_port=8085)
            master = DumpMaster(opts)
            master.addons.add(NetworkInterceptor(signals))
            try:
                await master.run()
            except KeyboardInterrupt:
                master.shutdown()

        asyncio.run(loop())
    except Exception as e:
        print(f"[PROXY] Proxy server failed to start: {e}")