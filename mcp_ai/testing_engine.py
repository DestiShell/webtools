import base64
import concurrent.futures
import json
import os
import re
import socket
import ssl
import time
import uuid
from urllib.parse import urljoin, urlparse, urlencode, parse_qsl, urlunparse

import requests
import urllib3

from app.paths import DIRSEARCH_DICC_FILE

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

COMMON_ROUTES_PRESETS = {
    "quick": [
        "", "robots.txt", "sitemap.xml", "favicon.ico", "manifest.json",
        "health", "healthz", "readyz", "status", "version", "metrics",
        "api", "api/v1", "api/v2", "api/health", "api/status", "api/docs",
        "docs", "swagger.json", "openapi.json", "graphql",
        "login", "register", "dashboard", "admin", "profile", "settings",
        ".well-known/security.txt", ".well-known/openid-configuration",
    ],
    "api": [
        "api", "api/v1", "api/v2", "api/v3", "api/health", "api/status",
        "api/version", "api/config", "api/users", "api/me", "api/auth",
        "graphql", "api/graphql", "swagger", "swagger-ui", "swagger.json",
        "openapi.json", "v2/api-docs", "v3/api-docs", "docs", "redoc",
    ],
    "web": [
        "robots.txt", "sitemap.xml", "manifest.json", "service-worker.js",
        "asset-manifest.json", "humans.txt", "crossdomain.xml",
        "login", "signin", "signup", "logout", "account", "dashboard",
        "search", "feed", "rss", "blog", "about", "contact",
    ],
}


def _make_session(target_url: str = "") -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": DEFAULT_UA})
    host = (urlparse(target_url).hostname or "").lower()
    if host in ("127.0.0.1", "localhost", "0.0.0.0", "::1"):
        s.trust_env = False
    return s


def normalize_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        raise ValueError("Empty URL")
    if not u.startswith(("http://", "https://")):
        if u.startswith(("localhost", "127.0.0.1", "0.0.0.0")):
            u = "http://" + u
        else:
            u = "https://" + u
    return u


def inspect_tls(hostname: str, port: int = 443, timeout: float = 5.0) -> dict:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                return {
                    "valid_cert": True,
                    "protocol": ssock.version(),
                    "cipher": ssock.cipher()[0] if ssock.cipher() else "",
                    "subject": dict(x[0] for x in cert.get("subject", [])),
                    "issuer": dict(x[0] for x in cert.get("issuer", [])),
                    "notAfter": cert.get("notAfter", ""),
                }
    except Exception as exc:
        return {"valid_cert": False, "error": str(exc)}


def audit_site_overview(url: str, timeout: float = 10.0) -> dict:
    """Comprehensive site diagnostics: latency, TLS, security headers, cookies, SEO/meta, robots/sitemap."""
    target = normalize_url(url)
    parsed = urlparse(target)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    session = _make_session(target)
    t0 = time.perf_counter()
    resp = session.get(
        target,
        timeout=timeout,
        verify=False,
        allow_redirects=True,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    hdrs_lower = {k.lower(): v for k, v in resp.headers.items()}
    recommended_headers = [
        "strict-transport-security",
        "content-security-policy",
        "x-content-type-options",
        "x-frame-options",
        "referrer-policy",
        "permissions-policy",
    ]
    present_headers = {h: hdrs_lower[h] for h in recommended_headers if h in hdrs_lower}
    missing_headers = [h for h in recommended_headers if h not in hdrs_lower]

    cookies_report = []
    raw_set_cookies = resp.raw.headers.getlist("Set-Cookie") if hasattr(resp.raw, "headers") and hasattr(resp.raw.headers, "getlist") else []
    if not raw_set_cookies and "set-cookie" in hdrs_lower:
        raw_set_cookies = [hdrs_lower["set-cookie"]]

    for sc in raw_set_cookies:
        low = sc.lower()
        name_part = sc.split(";", 1)[0].split("=", 1)[0].strip()
        cookies_report.append({
            "name": name_part,
            "secure": "secure" in low,
            "httpOnly": "httponly" in low,
            "sameSite": (re.search(r"samesite=([a-z]+)", low).group(1) if re.search(r"samesite=([a-z]+)", low) else "missing"),
        })

    html = resp.text or ""
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    title = title_m.group(1).strip() if title_m else ""

    tech_hints = []
    for header_key in ("server", "x-powered-by", "via", "cf-ray", "x-vercel-id", "x-nextjs-cache"):
        if header_key in hdrs_lower:
            tech_hints.append(f"{header_key}: {hdrs_lower[header_key]}")
    if "/_next/" in html:
        tech_hints.append("Next.js")
    if "id=\"__nuxt\"" in html or "/_nuxt/" in html:
        tech_hints.append("Nuxt")
    if "ng-version=" in html:
        tech_hints.append("Angular")
    if "vite" in html.lower():
        tech_hints.append("Vite")
    if "wp-content" in html:
        tech_hints.append("WordPress")

    tls_info = None
    if parsed.scheme == "https" and parsed.hostname:
        tls_info = inspect_tls(parsed.hostname, parsed.port or 443)

    aux = {}
    for aux_file in ("robots.txt", "sitemap.xml"):
        try:
            r_aux = session.get(f"{origin}/{aux_file}", timeout=5, verify=False)
            aux[aux_file] = {
                "status": r_aux.status_code,
                "found": r_aux.status_code == 200 and len(r_aux.text) > 0,
                "preview": r_aux.text[:400] if r_aux.status_code == 200 else "",
            }
        except Exception:
            aux[aux_file] = {"status": 0, "found": False}

    return {
        "requested_url": target,
        "final_url": resp.url,
        "redirect_chain": [r.url for r in resp.history],
        "status_code": resp.status_code,
        "latency_ms": elapsed_ms,
        "content_type": resp.headers.get("Content-Type", ""),
        "body_bytes": len(resp.content),
        "page_title": title,
        "tls": tls_info,
        "tech_stack_hints": tech_hints,
        "security_headers_present": present_headers,
        "security_headers_missing": missing_headers,
        "cookies_audit": cookies_report,
        "auxiliary_files": aux,
    }


def crawl_and_analyze_assets(url: str, max_pages: int = 8, inspect_js: bool = True) -> dict:
    """Crawls same-origin pages & JS bundles to map routes, forms, API endpoints, broken links, and config leaks."""
    start_url = normalize_url(url)
    base_parsed = urlparse(start_url)
    origin = f"{base_parsed.scheme}://{base_parsed.netloc}"

    visited_pages = []
    queue = [start_url]
    seen = {start_url}

    js_urls = set()
    discovered_links = set()
    forms_found = []
    api_routes = set()
    diagnostics = []

    endpoint_re = re.compile(r"""['"`]((?:/api/|/v[1-9]/|/graphql|/auth/|/admin/)[a-zA-Z0-9_\-./?=&]+)['"`]""")
    url_re = re.compile(r"""(?:href|src|action)=['"]([^'"#]+)['"]""", re.IGNORECASE)
    form_re = re.compile(r"<form\b([^>]*)>(.*?)</form>", re.IGNORECASE | re.DOTALL)
    input_re = re.compile(r"<(?:input|textarea|select)\b([^>]*)>", re.IGNORECASE)
    attr_re = re.compile(r"""([a-zA-Z0-9_-]+)=['"]([^'"]*)['"]""")

    session = _make_session(start_url)

    while queue and len(visited_pages) < max(1, min(max_pages, 30)):
        curr = queue.pop(0)
        try:
            t0 = time.perf_counter()
            r = session.get(curr, timeout=8, verify=False)
            dt = round((time.perf_counter() - t0) * 1000, 1)
        except Exception as exc:
            visited_pages.append({"url": curr, "status": 0, "error": str(exc)})
            continue

        ctype = r.headers.get("Content-Type", "")
        visited_pages.append({
            "url": curr,
            "status": r.status_code,
            "latency_ms": dt,
            "content_type": ctype,
            "size": len(r.content),
        })

        if r.status_code >= 400:
            diagnostics.append(f"HTTP {r.status_code} on page {curr}")
            continue

        if "html" not in ctype.lower() and not r.text.lstrip().startswith("<"):
            continue

        text = r.text
        for m in endpoint_re.finditer(text):
            api_routes.add(m.group(1))

        for fm in form_re.finditer(text):
            f_attrs = dict(attr_re.findall(fm.group(1)))
            inputs = []
            for im in input_re.finditer(fm.group(2)):
                ia = dict(attr_re.findall(im.group(1)))
                inputs.append({
                    "name": ia.get("name", ""),
                    "type": ia.get("type", "text"),
                    "id": ia.get("id", ""),
                    "required": "required" in im.group(1).lower(),
                })
            forms_found.append({
                "page": curr,
                "action": urljoin(curr, f_attrs.get("action", "")),
                "method": f_attrs.get("method", "GET").upper(),
                "inputs": inputs,
            })

        for raw_link in url_re.findall(text):
            if raw_link.startswith(("javascript:", "mailto:", "tel:", "data:")):
                continue
            full = urljoin(curr, raw_link).split("#", 1)[0]
            p = urlparse(full)
            if full.lower().split("?", 1)[0].endswith((".js", ".mjs")):
                js_urls.add(full)
                continue
            if p.netloc == base_parsed.netloc:
                discovered_links.add(full)
                ext_check = p.path.lower()
                if not ext_check.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".css", ".ico", ".woff", ".woff2", ".pdf", ".zip")):
                    if full not in seen and len(seen) < max_pages * 3:
                        seen.add(full)
                        queue.append(full)

    analyzed_scripts = []
    sourcemaps_exposed = []
    if inspect_js:
        for jurl in list(js_urls)[:15]:
            try:
                jr = session.get(jurl, timeout=8, verify=False)
                jtext = jr.text or ""
                found_eps = sorted(set(m.group(1) for m in endpoint_re.finditer(jtext)))
                for ep in found_eps:
                    api_routes.add(ep)
                has_map = "sourceMappingURL=" in jtext
                if has_map:
                    map_url = jurl + ".map"
                    mr = session.head(map_url, timeout=4, verify=False)
                    if mr.status_code == 200:
                        sourcemaps_exposed.append(map_url)
                analyzed_scripts.append({
                    "url": jurl,
                    "status": jr.status_code,
                    "size": len(jr.content),
                    "endpoints_found": found_eps[:30],
                })
            except Exception:
                continue

    return {
        "origin": origin,
        "pages_visited": visited_pages,
        "same_origin_links_count": len(discovered_links),
        "same_origin_links_sample": sorted(discovered_links)[:60],
        "forms": forms_found,
        "discovered_api_routes": sorted(api_routes),
        "scripts_analyzed": analyzed_scripts,
        "exposed_sourcemaps": sourcemaps_exposed,
        "diagnostics": diagnostics,
    }


def scan_site_routes(
    url: str,
    preset: str = "quick",
    custom_paths: list = None,
    threads: int = 12,
    include_statuses: list = None,
) -> dict:
    """Multi-threaded route & endpoint discovery with automatic SPA soft-404 filtering."""
    target = normalize_url(url)
    parsed = urlparse(target)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    if custom_paths:
        paths = [p.lstrip("/") for p in custom_paths]
    elif preset == "dirsearch" and os.path.exists(DIRSEARCH_DICC_FILE):
        with open(DIRSEARCH_DICC_FILE, "r", encoding="utf-8", errors="ignore") as f:
            paths = [ln.strip().lstrip("/") for ln in f if ln.strip() and not ln.startswith("#")][:800]
    else:
        paths = list(COMMON_ROUTES_PRESETS.get(preset, COMMON_ROUTES_PRESETS["quick"]))

    allowed = set(include_statuses or [200, 201, 204, 301, 302, 307, 308, 401, 403, 405, 500])

    session = _make_session(target)
    # Calibrate soft-404 baseline for single-page apps
    soft404_len = None
    try:
        probe_url = f"{origin}/__qa_nonexistent_{uuid.uuid4().hex[:10]}"
        r404 = session.get(probe_url, timeout=5, verify=False, allow_redirects=False)
        if r404.status_code == 200:
            soft404_len = len(r404.content)
    except Exception:
        pass

    results = []

    def _probe(rel_path: str):
        full_url = f"{origin}/{rel_path}" if rel_path else f"{origin}/"
        try:
            t0 = time.perf_counter()
            r = session.get(
                full_url,
                timeout=6,
                verify=False,
                allow_redirects=False,
            )
            dt = round((time.perf_counter() - t0) * 1000, 1)
            if r.status_code not in allowed:
                return None
            clen = len(r.content)
            if soft404_len is not None and r.status_code == 200 and rel_path and abs(clen - soft404_len) <= 32:
                return None
            return {
                "path": "/" + rel_path,
                "url": full_url,
                "status": r.status_code,
                "content_type": r.headers.get("Content-Type", ""),
                "size": clen,
                "latency_ms": dt,
                "redirect": r.headers.get("Location", ""),
            }
        except Exception:
            return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(threads, 32))) as pool:
        for item in pool.map(_probe, paths):
            if item:
                results.append(item)

    results.sort(key=lambda x: (x["status"], x["path"]))
    return {
        "origin": origin,
        "probed_count": len(paths),
        "soft404_baseline_bytes": soft404_len,
        "found_count": len(results),
        "routes": results,
    }


def send_custom_http(
    url: str,
    method: str = "GET",
    headers: dict = None,
    query_params: dict = None,
    body: str = None,
    json_body: dict = None,
    use_local_proxy: bool = False,
    follow_redirects: bool = True,
    timeout: float = 12.0,
) -> dict:
    """Custom HTTP request runner for API contract testing & endpoint verification."""
    target = normalize_url(url)
    req_headers = {"User-Agent": DEFAULT_UA}
    if headers:
        req_headers.update(headers)

    session = _make_session(target)
    if use_local_proxy:
        session.trust_env = False
    proxies = {"http": "http://127.0.0.1:8085", "https": "http://127.0.0.1:8085"} if use_local_proxy else None

    t0 = time.perf_counter()
    resp = session.request(
        method=method.upper(),
        url=target,
        headers=req_headers,
        params=query_params,
        data=body.encode("utf-8") if isinstance(body, str) and json_body is None else body,
        json=json_body,
        proxies=proxies,
        verify=False,
        allow_redirects=follow_redirects,
        timeout=timeout,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

    body_preview = resp.text[:8000]
    parsed_json = None
    if "json" in resp.headers.get("Content-Type", "").lower():
        try:
            parsed_json = resp.json()
        except Exception:
            pass

    return {
        "url": resp.url,
        "method": method.upper(),
        "status_code": resp.status_code,
        "latency_ms": elapsed_ms,
        "headers": dict(resp.headers),
        "size_bytes": len(resp.content),
        "json": parsed_json,
        "body_preview": body_preview if parsed_json is None else None,
    }


def test_endpoint_resilience(
    url: str,
    method: str = "GET",
    param_name: str = "",
    location: str = "query",
    headers: dict = None,
) -> dict:
    """QA boundary & input validation testing on an endpoint parameter (types, empty, unicode, special chars, reflection, 5xx errors)."""
    target = normalize_url(url)
    req_headers = {"User-Agent": DEFAULT_UA}
    if headers:
        req_headers.update(headers)

    canary = "wtqa" + uuid.uuid4().hex[:6]
    test_cases = [
        ("baseline", "test123"),
        ("empty_string", ""),
        ("long_string_2k", "A" * 2048),
        ("negative_number", "-1"),
        ("zero", "0"),
        ("large_int", "99999999999999999999"),
        ("unicode_utf8", "тест_日本語_🚀"),
        ("html_reflection_canary", f"<{canary}>\"'{canary}"),
        ("quote_syntax_check", f"'{canary}\""),
        ("json_meta_chars", "{\"test\":null}"),
        ("path_dot_segments", "../test"),
    ]

    parsed = urlparse(target)
    base_qs = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if not param_name:
        param_name = next(iter(base_qs.keys()), "q")

    session = _make_session(target)
    findings = []
    cases_out = []

    for label, val in test_cases:
        try:
            t0 = time.perf_counter()
            if location == "json":
                r = session.request(
                    method.upper(),
                    target,
                    headers=req_headers,
                    json={param_name: val},
                    timeout=8,
                    verify=False,
                )
            elif location == "form":
                r = session.request(
                    method.upper(),
                    target,
                    headers=req_headers,
                    data={param_name: val},
                    timeout=8,
                    verify=False,
                )
            else:
                qs = dict(base_qs)
                qs[param_name] = val
                rebuilt = urlunparse(parsed._replace(query=urlencode(qs)))
                r = session.request(method.upper(), rebuilt, headers=req_headers, timeout=8, verify=False)

            dt = round((time.perf_counter() - t0) * 1000, 1)
            text = r.text or ""
            unescaped_reflected = (f"<{canary}>" in text) if "canary" in label else False

            if r.status_code >= 500:
                findings.append(f"Server error HTTP {r.status_code} triggered by case '{label}'")
            if unescaped_reflected:
                findings.append(f"Unescaped HTML tag reflection detected on parameter '{param_name}'")

            for trace_sig in ("Traceback (most recent call last)", "SQL syntax", "ReferenceError:", "TypeError:", "Exception in thread", "Stack trace:"):
                if trace_sig.lower() in text.lower():
                    findings.append(f"Verbose stack trace / error signature ('{trace_sig}') exposed on case '{label}'")

            cases_out.append({
                "case": label,
                "status": r.status_code,
                "size": len(r.content),
                "latency_ms": dt,
                "unescaped_reflection": unescaped_reflected,
            })
        except Exception as exc:
            cases_out.append({"case": label, "error": str(exc)})

    return {
        "url": target,
        "tested_parameter": param_name,
        "location": location,
        "cases": cases_out,
        "anomalies_and_findings": sorted(set(findings)),
    }


def check_cors_and_http_methods(url: str) -> dict:
    """Checks HTTP OPTIONS / allowed methods and CORS policy configuration."""
    target = normalize_url(url)
    parsed = urlparse(target)
    test_origin = "https://example-external-origin.test"

    session = _make_session(target)
    cors_results = []
    for origin_hdr in (test_origin, "null"):
        try:
            r = session.get(
                target,
                headers={"User-Agent": DEFAULT_UA, "Origin": origin_hdr},
                timeout=7,
                verify=False,
            )
            acao = r.headers.get("Access-Control-Allow-Origin", "")
            acac = r.headers.get("Access-Control-Allow-Credentials", "")
            cors_results.append({
                "tested_origin": origin_hdr,
                "allow_origin": acao,
                "allow_credentials": acac,
                "permissive_with_credentials": (acao in (origin_hdr, "*") and acac.lower() == "true"),
            })
        except Exception as exc:
            cors_results.append({"tested_origin": origin_hdr, "error": str(exc)})

    methods_info = {}
    try:
        opt = session.options(target, headers={"User-Agent": DEFAULT_UA}, timeout=7, verify=False)
        methods_info = {
            "options_status": opt.status_code,
            "allow_header": opt.headers.get("Allow", ""),
            "access_control_allow_methods": opt.headers.get("Access-Control-Allow-Methods", ""),
        }
    except Exception as exc:
        methods_info = {"error": str(exc)}

    return {
        "url": target,
        "host": parsed.netloc,
        "options_probe": methods_info,
        "cors_checks": cors_results,
    }


def inspect_jwt_token(token: str) -> dict:
    """Decodes and validates JWT structure, claims, expiration, and algorithm metadata."""
    parts = (token or "").strip().split(".")
    if len(parts) != 3:
        return {"valid_format": False, "error": "Token does not have 3 dot-separated parts"}

    def _b64_json(seg: str):
        padded = seg + "=" * (-len(seg) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        return json.loads(raw.decode("utf-8"))

    try:
        header = _b64_json(parts[0])
        payload = _b64_json(parts[1])
    except Exception as exc:
        return {"valid_format": False, "error": f"Failed to decode JWT base64 JSON: {exc}"}

    now = int(time.time())
    exp = payload.get("exp")
    notes = []
    if str(header.get("alg", "")).lower() == "none":
        notes.append("Algorithm is set to 'none' (unsigned token)")
    if exp is None:
        notes.append("No 'exp' expiration claim present")
    elif isinstance(exp, (int, float)) and exp < now:
        notes.append(f"Token expired {int(now - exp)} seconds ago")

    return {
        "valid_format": True,
        "header": header,
        "payload": payload,
        "signature_present": bool(parts[2]),
        "notes": notes,
    }
