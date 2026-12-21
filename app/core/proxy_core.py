import asyncio
import json
import os
import re
import threading
import time
import uuid
from PyQt6.QtCore import QObject, pyqtSignal

try:
    from mitmproxy import options, http
    from mitmproxy.tools.dump import DumpMaster
    HAS_MITMPROXY = True
except ImportError:
    HAS_MITMPROXY = False
    print("[WARN] mitmproxy not installed — proxy features disabled")

from app.paths import RULES_STORAGE_FILE

# Untouched upstream responses so Studio Reset never loses original code
ORIGINAL_CACHE = {}
# Active text cache shared across Studio, Network, and Path Scanner
NETWORK_CACHE = {}
# Metadata cache (content-type, status, method) for Studio & Scanner
RESOURCE_META = {}

# Studio live payload overrides: url -> str
USER_INJECTIONS = {}
DISABLED_INJECTIONS = set()

# Live intercept / block rules: pattern -> {"action": "live_req"|"live_res"|"block", "enabled": True, "ctype": str}
INTERCEPT_RULES = {}

# Pending paused flows waiting for non-modal intercept window decision
PENDING_INTERCEPTS = {}

# Proxy-level cookie manipulation rules
COOKIE_RULES = {
    "url_rules": {},
    "replace_rules": [],
    "strip_httponly": False,
    "strip_secure": False,
    "strip_samesite": False,
}

# Master toggle + Smart Auto-Patcher rules list:
# [{"id": str, "search": str, "replace": str, "mode": "smart_case"|"exact"|"ignore_case"|"regex",
#   "boundary": "anywhere"|"token"|"json_str", "scope": "response"|"request"|"both"|"all"|"headers",
#   "ctype_filter": "all"|"json", "url_pattern": str, "status_override": int|None,
#   "word_only": bool, "enabled": bool, "hits": int}]
AUTO_PATCH_MASTER = {"enabled": True}
AUTO_PATCH_RULES = []


def load_persisted_rules():
    if not os.path.exists(RULES_STORAGE_FILE):
        return
    try:
        with open(RULES_STORAGE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            AUTO_PATCH_MASTER["enabled"] = bool(data.get("master_enabled", True))
            rules = data.get("auto_patch_rules", [])
            if isinstance(rules, list):
                AUTO_PATCH_RULES.clear()
                for r in rules:
                    if isinstance(r, dict) and r.get("search") is not None:
                        r.setdefault("id", uuid.uuid4().hex[:8])
                        r.setdefault("hits", 0)
                        r.setdefault("enabled", True)
                        r.setdefault("mode", "smart_case")
                        r.setdefault("boundary", "token" if r.get("word_only") else "anywhere")
                        r.setdefault("scope", "both")
                        r.setdefault("ctype_filter", "all")
                        r.setdefault("url_pattern", "")
                        AUTO_PATCH_RULES.append(r)
            c_rules = data.get("cookie_rules")
            if isinstance(c_rules, dict):
                COOKIE_RULES["url_rules"].update(c_rules.get("url_rules", {}))
                COOKIE_RULES["replace_rules"] = list(c_rules.get("replace_rules", []))
                COOKIE_RULES["strip_httponly"] = bool(c_rules.get("strip_httponly", False))
                COOKIE_RULES["strip_secure"] = bool(c_rules.get("strip_secure", False))
                COOKIE_RULES["strip_samesite"] = bool(c_rules.get("strip_samesite", False))
    except Exception as e:
        print(f"[RULES LOAD WARN] {e}")


def save_persisted_rules():
    try:
        clean_rules = []
        for r in AUTO_PATCH_RULES:
            copy_r = dict(r)
            clean_rules.append(copy_r)
        payload = {
            "master_enabled": AUTO_PATCH_MASTER["enabled"],
            "auto_patch_rules": clean_rules,
            "cookie_rules": COOKIE_RULES,
        }
        with open(RULES_STORAGE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[RULES SAVE WARN] {e}")


def match_url_pattern(url: str, pattern: str) -> bool:
    if not pattern or pattern == "*":
        return True
    if "*" in pattern:
        regex = "^" + ".*".join(re.escape(part) for part in pattern.split("*")) + "$"
        try:
            return bool(re.search(regex, url, re.IGNORECASE))
        except re.error:
            pass
    return pattern.lower() in url.lower()


_match_url_pattern = match_url_pattern


def _match_intercept(url: str):
    if url in INTERCEPT_RULES:
        rule = INTERCEPT_RULES[url]
        if rule.get("enabled", True):
            return rule, url
    for pattern, rule in list(INTERCEPT_RULES.items()):
        if not rule.get("enabled", True):
            continue
        if match_url_pattern(url, pattern):
            return rule, pattern
    return None, None


def smart_case_transform(matched: str, replacement: str) -> str:
    """
    Transforms `replacement` to mirror the casing pattern of `matched`:
      "user" -> "admin"
      "USER" -> "ADMIN"
      "User" -> "Admin"
      "uSER" -> "aDMIN"
      "UserRole" -> "Admin..." (preserves leading case + replacement's inner case)
    """
    if not replacement:
        return ""
    if not matched:
        return replacement

    # Check letters in matched string
    alpha_chars = [ch for ch in matched if ch.isalpha()]
    if not alpha_chars:
        return replacement

    # 1. ALL UPPERCASE ("USER" -> "ADMIN", "U" -> "A")
    if all(ch.isupper() for ch in alpha_chars):
        # Single char edge case: if matched is 1 uppercase char ("U") and replacement is multi-char ("admin"),
        # Title Case ("Admin") reads cleaner unless replacement itself is uppercase; if len >= 2, always ALL CAPS.
        if len(alpha_chars) >= 2:
            return replacement.upper()
        return replacement.upper() if len(replacement) == 1 else (replacement[0].upper() + replacement[1:].lower())

    # 2. all lowercase ("user" -> "admin")
    if all(ch.islower() for ch in alpha_chars):
        return replacement.lower()

    # 3. Title Case ("User" -> "Admin")
    if matched[0].isupper() and all(ch.islower() for ch in alpha_chars[1:]):
        return replacement[0].upper() + replacement[1:].lower()

    # 4. Inverted Title Case ("uSER" -> "aDMIN")
    if matched[0].islower() and len(alpha_chars) > 1 and all(ch.isupper() for ch in alpha_chars[1:]):
        return replacement[0].lower() + replacement[1:].upper()

    # 5. PascalCase / camelCase fallback preserving leading character case
    if matched[0].isupper():
        return replacement[0].upper() + replacement[1:]
    if matched[0].islower():
        return replacement[0].lower() + replacement[1:]
    return replacement


_smart_case_transform = smart_case_transform


def _build_rule_regex(search: str, mode: str, boundary: str):
    if mode == "regex":
        return re.compile(search)

    escaped = re.escape(search)
    if boundary == "token":
        escaped = r"(?<![A-Za-z0-9])" + escaped + r"(?![A-Za-z0-9])"
    elif boundary == "json_str":
        # Match exact string value inside quotes: "user" -> "admin"
        escaped = r'(?<=")' + escaped + r'(?=")'

    flags = 0 if mode == "exact" else re.IGNORECASE
    return re.compile(escaped, flags)


def apply_auto_patch_text(text: str, url: str, target_part: str, ctype: str = ""):
    """
    Applies active AUTO_PATCH_RULES to `text`.
    target_part: 'request' | 'response' | 'headers'
    Returns (patched_text, total_hits_applied)
    """
    if not text or not AUTO_PATCH_RULES or not AUTO_PATCH_MASTER.get("enabled", True):
        return text, 0

    total_hits = 0
    current = text
    ctype_low = (ctype or "").lower()

    for rule in list(AUTO_PATCH_RULES):
        if not rule.get("enabled", True):
            continue
        search = rule.get("search", "")
        if not search:
            continue
        replace_val = rule.get("replace", "")
        scope = rule.get("scope", "both")

        # Scope check
        if target_part == "request" and scope not in ("request", "both", "all"):
            continue
        if target_part == "response" and scope not in ("response", "both", "all"):
            continue
        if target_part == "headers" and scope not in ("headers", "all"):
            continue

        # Content-Type filter check (for body patching)
        c_filter = rule.get("ctype_filter", "all")
        if c_filter == "json" and target_part in ("request", "response"):
            looks_json = ("json" in ctype_low) or current.lstrip().startswith(("{", "["))
            if not looks_json:
                continue

        # URL filter check
        url_pat = rule.get("url_pattern", "").strip()
        if url_pat and not match_url_pattern(url, url_pat):
            continue

        mode = rule.get("mode", "smart_case")
        boundary = rule.get("boundary") or ("token" if rule.get("word_only") else "anywhere")

        try:
            pattern = _build_rule_regex(search, mode, boundary)
            if mode == "regex":
                current, count = pattern.subn(replace_val, current)
            elif mode in ("exact", "ignore_case"):
                current, count = pattern.subn(lambda _, r=replace_val: r, current)
            else:
                current, count = pattern.subn(
                    lambda m, r=replace_val: smart_case_transform(m.group(0), r),
                    current,
                )

            if count > 0:
                rule["hits"] = rule.get("hits", 0) + count
                total_hits += count
        except re.error:
            continue

    return current, total_hits


def add_auto_patch_rule(
    search: str,
    replace: str,
    mode: str = "smart_case",
    scope: str = "both",
    url_pattern: str = "",
    word_only: bool = False,
    boundary: str = None,
    ctype_filter: str = "all",
    status_override: int = None,
):
    resolved_boundary = boundary if boundary else ("token" if word_only else "anywhere")
    rule = {
        "id": uuid.uuid4().hex[:8],
        "search": search,
        "replace": replace,
        "mode": mode,
        "boundary": resolved_boundary,
        "word_only": resolved_boundary == "token",
        "scope": scope,
        "ctype_filter": ctype_filter or "all",
        "url_pattern": url_pattern or "",
        "status_override": int(status_override) if status_override else None,
        "enabled": True,
        "hits": 0,
    }
    AUTO_PATCH_RULES.append(rule)
    save_persisted_rules()
    return rule


def release_intercept(fid, action="send", new_body=None, new_headers=None, new_status=None):
    pending = PENDING_INTERCEPTS.get(fid)
    if pending:
        pending["result_action"] = action
        pending["result_body"] = new_body
        pending["result_headers"] = new_headers
        pending["result_status"] = new_status
        pending["event"].set()


def release_all_intercepts(action="send"):
    for fid, pending in list(PENDING_INTERCEPTS.items()):
        pending["result_action"] = action
        pending["result_body"] = None
        pending["result_headers"] = None
        pending["result_status"] = None
        pending["event"].set()


def find_studio_injection(url: str):
    if url in USER_INJECTIONS and url not in DISABLED_INJECTIONS:
        return USER_INJECTIONS[url]
    base = url.split("#", 1)[0]
    if base in USER_INJECTIONS and base not in DISABLED_INJECTIONS:
        return USER_INJECTIONS[base]
    return None


_find_studio_injection = find_studio_injection


def is_text_ctype(ctype: str, url: str = "") -> bool:
    c = (ctype or "").lower()
    if any(t in c for t in ("text/", "javascript", "json", "xml", "html", "css", "x-www-form-urlencoded", "graphql", "svg", "manifest")):
        return True
    u = url.split("?", 1)[0].lower()
    if any(u.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".mp4", ".webm", ".mp3", ".pdf", ".zip")):
        return False
    return u.endswith((".js", ".mjs", ".cjs", ".css", ".html", ".htm", ".json", ".xml", ".txt", ".map", ".php", ".asp", ".aspx", ".jsp"))


_is_text_ctype = is_text_ctype


def _guess_fallback_ctype(url: str, existing_ctype: str = "") -> str:
    if existing_ctype:
        return existing_ctype
    u = url.split("?", 1)[0].lower()
    if u.endswith((".js", ".mjs")):
        return "application/javascript; charset=utf-8"
    if u.endswith(".css"):
        return "text/css; charset=utf-8"
    if u.endswith(".json"):
        return "application/json; charset=utf-8"
    if u.endswith(".xml"):
        return "application/xml; charset=utf-8"
    return "text/html; charset=utf-8"


def _apply_modified_response(flow: http.HTTPFlow, new_text: str, fallback_ctype: str = "text/html; charset=utf-8", marker: str = "patched"):
    encoded = new_text.encode("utf-8")
    if flow.response is None:
        flow.response = http.Response.make(
            200,
            encoded,
            {
                "Content-Type": fallback_ctype,
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Access-Control-Allow-Origin": "*",
                "X-WebTools": marker,
            },
        )
        return

    for h in ("Content-Encoding", "content-encoding", "Transfer-Encoding", "transfer-encoding", "Content-Length", "content-length"):
        if h in flow.response.headers:
            del flow.response.headers[h]

    flow.response.raw_content = encoded
    flow.response.headers["Content-Length"] = str(len(encoded))
    flow.response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    flow.response.headers["X-WebTools"] = marker


class ProxySignals(QObject):
    # fid, method, url, status, resp_ctype, req_headers_json, req_body, resp_headers_json, resp_body, tags_json
    log_request = pyqtSignal(str, str, str, str, str, str, str, str, str, str)

    # fid, method, url, status_code, headers_json, body, ctype
    intercept_hit = pyqtSignal(str, str, str, int, str, str, str)
    # fid, method, url, headers_json, body, ctype
    intercept_req_hit = pyqtSignal(str, str, str, str, str, str)

    # Notify UI when auto-patch hit counters change
    auto_patch_updated = pyqtSignal()


class NetworkInterceptor:
    def __init__(self, signals: ProxySignals):
        self.signals = signals
        self._last_patch_emit = 0.0

    def _notify_auto_patch(self):
        now = time.monotonic()
        if now - self._last_patch_emit > 0.25:
            self._last_patch_emit = now
            self.signals.auto_patch_updated.emit()

    def _decode_bytes(self, raw: bytes) -> str:
        if not raw:
            return ""
        if len(raw) > 5 * 1024 * 1024:
            return ""
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin1", errors="ignore")

    async def request(self, flow: http.HTTPFlow):
        url = flow.request.url
        flow.metadata["wt_start"] = time.monotonic()
        is_internal = flow.request.headers.get("X-WebTools-Internal") == "1"
        if is_internal:
            del flow.request.headers["X-WebTools-Internal"]
            flow.metadata["wt_internal"] = True

        flow.metadata["wt_tags"] = []

        # 1. Block rule check
        rule, _ = _match_intercept(url)
        if not is_internal and rule and rule.get("action") == "block":
            flow.metadata["wt_tags"].append("BLOCKED")
            flow.response = http.Response.make(
                403,
                b"Blocked by WebTools Interceptor",
                {"Content-Type": "text/plain; charset=utf-8", "X-WebTools": "blocked"},
            )
            return

        # 2. Proxy Cookie Manipulation
        cookie_header = flow.request.headers.get("Cookie", "")
        original_cookie = cookie_header

        if cookie_header:
            for r in list(COOKIE_RULES.get("replace_rules", [])):
                s_val = r.get("search", "")
                if s_val:
                    cookie_header = cookie_header.replace(s_val, r.get("replace", ""))

        for url_part, new_cookie in list(COOKIE_RULES.get("url_rules", {}).items()):
            if match_url_pattern(url, url_part):
                if cookie_header:
                    c_dict = {}
                    for p in cookie_header.split(";"):
                        p = p.strip()
                        if "=" in p:
                            k, v = p.split("=", 1)
                            c_dict[k.strip()] = v.strip()
                        elif p:
                            c_dict[p] = ""
                    for p in new_cookie.split(";"):
                        p = p.strip()
                        if "=" in p:
                            k, v = p.split("=", 1)
                            c_dict[k.strip()] = v.strip()
                        elif p:
                            c_dict[p] = ""
                    cookie_header = "; ".join([f"{k}={v}" if v != "" else k for k, v in c_dict.items()])
                else:
                    cookie_header = new_cookie

        if cookie_header != original_cookie:
            if cookie_header:
                flow.request.headers["Cookie"] = cookie_header
            elif "Cookie" in flow.request.headers:
                del flow.request.headers["Cookie"]
            flow.metadata["wt_tags"].append("COOKIE")

        # 3. Smart Auto-Patcher on Request Headers & Body
        if AUTO_PATCH_RULES and AUTO_PATCH_MASTER.get("enabled", True) and not is_internal:
            req_hits = 0
            req_ctype = flow.request.headers.get("Content-Type", "")
            for hk in list(flow.request.headers.keys()):
                if hk.lower() in ("host", "content-length", "accept-encoding", "connection", "user-agent"):
                    continue
                hv = flow.request.headers.get(hk, "")
                new_hv, h_count = apply_auto_patch_text(hv, url, "headers", req_ctype)
                if h_count > 0:
                    flow.request.headers[hk] = new_hv
                    req_hits += h_count

            raw_req = flow.request.raw_content or flow.request.content
            if raw_req and is_text_ctype(req_ctype, url):
                body_str = self._decode_bytes(raw_req)
                if body_str:
                    patched_body, b_count = apply_auto_patch_text(body_str, url, "request", req_ctype)
                    if b_count > 0:
                        encoded = patched_body.encode("utf-8")
                        flow.request.raw_content = encoded
                        flow.request.headers["Content-Length"] = str(len(encoded))
                        req_hits += b_count

            if req_hits > 0:
                flow.metadata["wt_tags"].append("AUTO-PATCH")
                self._notify_auto_patch()

        # 4. Live Request Intercept (Non-blocking async wait, UI uses non-modal window)
        if not is_internal and rule and rule.get("action") == "live_req":
            fid = str(flow.id)
            try:
                raw = flow.request.raw_content or flow.request.content
                original_body = self._decode_bytes(raw) if raw else ""
                ctype = flow.request.headers.get("Content-Type", "application/x-www-form-urlencoded")
                headers_json = json.dumps(dict(flow.request.headers), ensure_ascii=False)

                event = threading.Event()
                PENDING_INTERCEPTS[fid] = {
                    "event": event,
                    "original_body": original_body,
                    "result_body": None,
                    "result_headers": None,
                    "result_status": None,
                    "result_action": "send",
                    "url": url,
                }

                self.signals.intercept_req_hit.emit(
                    fid, flow.request.method, url, headers_json, original_body, ctype
                )

                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, event.wait)

                pending = PENDING_INTERCEPTS.pop(fid, None)
                if pending:
                    if pending["result_action"] == "block":
                        flow.metadata["wt_tags"].append("BLOCKED")
                        flow.response = http.Response.make(
                            403,
                            b"Blocked by Live Request Interceptor",
                            {"Content-Type": "text/plain; charset=utf-8"},
                        )
                        return
                    elif pending["result_action"] == "send":
                        edited = False
                        if isinstance(pending.get("result_headers"), dict):
                            flow.request.headers.clear()
                            for hk, hv in pending["result_headers"].items():
                                flow.request.headers[str(hk)] = str(hv)
                            edited = True
                        if pending["result_body"] is not None:
                            encoded = pending["result_body"].encode("utf-8")
                            flow.request.raw_content = encoded
                            flow.request.headers["Content-Length"] = str(len(encoded))
                            edited = True
                        if edited:
                            flow.metadata["wt_tags"].append("EDITED-REQ")
            except Exception as e:
                print(f"[REQ INTERCEPT ERROR] {e}")
            finally:
                PENDING_INTERCEPTS.pop(fid, None)

        # Strip zstd so mitmproxy always decodes cleanly across builds
        if "Accept-Encoding" in flow.request.headers:
            ae = flow.request.headers["Accept-Encoding"]
            if "zstd" in ae.lower():
                cleaned = ", ".join(p.strip() for p in ae.split(",") if "zstd" not in p.lower())
                flow.request.headers["Accept-Encoding"] = cleaned or "gzip, deflate"

    async def response(self, flow: http.HTTPFlow):
        url = flow.request.url
        is_internal = bool(flow.metadata.get("wt_internal", False))
        tags = flow.metadata.get("wt_tags", [])
        resp_ctype = flow.response.headers.get("Content-Type", "") if flow.response else ""

        # 1. Save untouched upstream response to ORIGINAL_CACHE & NETWORK_CACHE first!
        # Guarantees Studio Reset and Path Scanner always see clean original source without conflict.
        is_text = bool(flow.response and is_text_ctype(resp_ctype, url))
        if is_text and flow.response and flow.response.content is not None:
            try:
                orig_text = flow.response.text
                if orig_text is not None and "blocked" not in (flow.response.headers.get("X-WebTools", "")):
                    ORIGINAL_CACHE[url] = orig_text
                    NETWORK_CACHE[url] = orig_text
                    RESOURCE_META[url] = {
                        "ctype": resp_ctype,
                        "status": flow.response.status_code,
                        "method": flow.request.method,
                    }
            except Exception:
                pass

        # 2. Set-Cookie attribute stripping if enabled in Cookie Manager
        if flow.response and not is_internal and (
            COOKIE_RULES.get("strip_httponly") or COOKIE_RULES.get("strip_secure") or COOKIE_RULES.get("strip_samesite")
        ):
            set_cookies = flow.response.headers.get_all("Set-Cookie")
            if set_cookies:
                modified_sc = []
                changed_sc = False
                for sc in set_cookies:
                    orig_sc = sc
                    if COOKIE_RULES.get("strip_httponly"):
                        sc = re.sub(r";\s*HttpOnly", "", sc, flags=re.IGNORECASE)
                    if COOKIE_RULES.get("strip_secure"):
                        sc = re.sub(r";\s*Secure", "", sc, flags=re.IGNORECASE)
                    if COOKIE_RULES.get("strip_samesite"):
                        sc = re.sub(r";\s*SameSite=[A-Za-z]+", "", sc, flags=re.IGNORECASE)
                    if sc != orig_sc:
                        changed_sc = True
                    modified_sc.append(sc)
                if changed_sc:
                    flow.response.headers.set_all("Set-Cookie", modified_sc)
                    if "COOKIE" not in tags:
                        tags.append("COOKIE")

        # 3. Studio Injection Override (cooperates cleanly with Network without short-circuiting)
        studio_applied = False
        injected_content = find_studio_injection(url) if not is_internal else None
        if injected_content is not None:
            fallback_ctype = _guess_fallback_ctype(url, resp_ctype)
            if flow.response and flow.response.status_code >= 400:
                flow.response.status_code = 200
            _apply_modified_response(flow, injected_content, fallback_ctype, marker="studio-injected")
            tags.append("STUDIO")
            studio_applied = True
            is_text = True

        # 4. Smart Auto-Patcher on Response Status, Headers & Body
        if AUTO_PATCH_RULES and AUTO_PATCH_MASTER.get("enabled", True) and flow.response and not is_internal:
            res_hits = 0

            # Optional status code override per rule
            for rule in list(AUTO_PATCH_RULES):
                if not rule.get("enabled", True):
                    continue
                st_ov = rule.get("status_override")
                if st_ov and flow.response.status_code in (401, 403, 404):
                    url_pat = rule.get("url_pattern", "").strip()
                    if not url_pat or match_url_pattern(url, url_pat):
                        flow.response.status_code = int(st_ov)
                        rule["hits"] = rule.get("hits", 0) + 1
                        res_hits += 1

            for hk in list(flow.response.headers.keys()):
                if hk.lower() in ("content-length", "content-encoding", "transfer-encoding", "connection"):
                    continue
                hv = flow.request.headers.get(hk, "") if False else flow.response.headers.get(hk, "")
                new_hv, h_count = apply_auto_patch_text(hv, url, "headers", resp_ctype)
                if h_count > 0:
                    flow.response.headers[hk] = new_hv
                    res_hits += h_count

            # Only auto-patch body if Studio did not explicitly hand-override this exact URL
            if is_text and not studio_applied:
                try:
                    body_text = flow.response.text or ""
                    if body_text:
                        patched_text, b_count = apply_auto_patch_text(body_text, url, "response", resp_ctype)
                        if b_count > 0:
                            _apply_modified_response(
                                flow,
                                patched_text,
                                _guess_fallback_ctype(url, resp_ctype),
                                marker="auto-patched",
                            )
                            res_hits += b_count
                except Exception as e:
                    print(f"[AUTO-PATCH RESP ERROR] {e}")

            if res_hits > 0:
                tags.append("AUTO-PATCH")
                self._notify_auto_patch()

        # 5. Live Response Intercept
        rule, _ = _match_intercept(url)
        if not is_internal and rule and rule.get("action") == "live_res":
            fid = str(flow.id)
            try:
                original_body = ""
                status_code = flow.response.status_code if flow.response else 200
                headers_json = json.dumps(dict(flow.response.headers) if flow.response else {}, ensure_ascii=False)
                if flow.response:
                    try:
                        original_body = flow.response.text or ""
                    except Exception:
                        original_body = self._decode_bytes(flow.response.content or b"")
                ctype = flow.response.headers.get("Content-Type", "application/json") if flow.response else "text/plain"

                event = threading.Event()
                PENDING_INTERCEPTS[fid] = {
                    "event": event,
                    "original_body": original_body,
                    "result_body": None,
                    "result_headers": None,
                    "result_status": None,
                    "result_action": "send",
                    "url": url,
                }

                self.signals.intercept_hit.emit(
                    fid, flow.request.method, url, status_code, headers_json, original_body, ctype
                )

                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, event.wait)

                pending = PENDING_INTERCEPTS.pop(fid, None)
                if pending:
                    if pending["result_action"] == "block":
                        tags.append("BLOCKED")
                        flow.response = http.Response.make(
                            403,
                            b"Blocked by Live Response Interceptor",
                            {"Content-Type": "text/plain; charset=utf-8"},
                        )
                    elif pending["result_action"] == "send":
                        edited = False
                        if flow.response and pending.get("result_status"):
                            try:
                                flow.response.status_code = int(pending["result_status"])
                                edited = True
                            except ValueError:
                                pass
                        if flow.response and isinstance(pending.get("result_headers"), dict):
                            flow.response.headers.clear()
                            for hk, hv in pending["result_headers"].items():
                                flow.response.headers[str(hk)] = str(hv)
                            edited = True
                        if pending["result_body"] is not None:
                            _apply_modified_response(flow, pending["result_body"], ctype, marker="live-edited")
                            edited = True
                        if edited:
                            tags.append("EDITED-RES")
            except Exception as e:
                print(f"[RESP INTERCEPT ERROR] {e}")
            finally:
                PENDING_INTERCEPTS.pop(fid, None)

        # 6. Emit unified log (skip internal scanner probes so Network list stays clean)
        if not is_internal:
            self._emit_log(flow, tags)

    async def error(self, flow: http.HTTPFlow):
        is_internal = bool(flow.metadata.get("wt_internal", False))
        if is_internal:
            return
        url = flow.request.url if flow.request else ""
        tags = flow.metadata.get("wt_tags", [])
        injected = find_studio_injection(url) if url else None
        if injected is not None:
            _apply_modified_response(flow, injected, _guess_fallback_ctype(url), marker="studio-offline")
            tags.append("STUDIO")
            self._emit_log(flow, tags, status_override="200")
            return
        tags.append("ERR")
        self._emit_log(flow, tags, status_override="ERR")

    def _emit_log(self, flow: http.HTTPFlow, tags: list, status_override: str = None):
        try:
            req_body = self._decode_bytes(flow.request.content or b"") if flow.request else ""
            status = status_override or (str(flow.response.status_code) if flow.response else "ERR")
            resp_ctype = ""
            resp_headers_dict = {}
            resp_body = ""

            if flow.response:
                resp_ctype = flow.response.headers.get("Content-Type", "")
                resp_headers_dict = dict(flow.response.headers)
                if is_text_ctype(resp_ctype, flow.request.url):
                    try:
                        txt = flow.response.text or ""
                        resp_body = txt[:250000] if len(txt) > 250000 else txt
                    except Exception:
                        resp_body = ""
            else:
                resp_ctype = flow.request.headers.get("Content-Type", "") if flow.request else ""

            req_headers_dict = dict(flow.request.headers) if flow.request else {}

            self.signals.log_request.emit(
                str(flow.id),
                flow.request.method,
                flow.request.url,
                status,
                resp_ctype,
                json.dumps(req_headers_dict, ensure_ascii=False),
                req_body[:250000] if len(req_body) > 250000 else req_body,
                json.dumps(resp_headers_dict, ensure_ascii=False),
                resp_body,
                json.dumps(list(dict.fromkeys(tags))),
            )
        except Exception as e:
            print(f"[LOG EMIT ERROR] {e}")


load_persisted_rules()


def run_proxy_server(signals: ProxySignals):
    if not HAS_MITMPROXY:
        print("[PROXY] mitmproxy not available, proxy server disabled")
        return

    try:
        async def _runner():
            opts = options.Options(
                listen_host="127.0.0.1",
                listen_port=8085,
                http2=False,
                ssl_insecure=True,
            )
            master = DumpMaster(opts, with_termlog=False, with_dumper=False)
            master.addons.add(NetworkInterceptor(signals))
            try:
                await master.run()
            except KeyboardInterrupt:
                master.shutdown()

        asyncio.run(_runner())
    except Exception as e:
        print(f"[PROXY] Proxy server failed to start: {e}")
