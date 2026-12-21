import argparse
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from mcp_ai.browser_client import BrowserBridgeClient
from mcp_ai.testing_engine import (
    audit_site_overview,
    check_cors_and_http_methods,
    crawl_and_analyze_assets,
    inspect_jwt_token,
    scan_site_routes,
    send_custom_http,
    test_endpoint_resilience,
)

SERVER_INFO = {
    "name": "webtools-qa-mcp",
    "version": "2.0.0",
}

SUPPORTED_PROTOCOL_VERSIONS = ["2025-03-26", "2024-11-05"]

bridge = BrowserBridgeClient()
_direct_controller = None
_activity_listeners = []


def set_direct_controller(controller, bridge_port: int = None):
    """Attach in-process BrowserBridgeController when MCP runs inside the WebTools GUI process."""
    global _direct_controller
    _direct_controller = controller
    if bridge_port:
        bridge.base_url = f"http://127.0.0.1:{bridge_port}"


def add_activity_listener(fn):
    if fn not in _activity_listeners:
        _activity_listeners.append(fn)


def _emit_activity(method: str, detail: str, ok: bool = True):
    ev = {
        "ts": time.strftime("%H:%M:%S"),
        "method": method,
        "detail": detail,
        "ok": ok,
    }
    for fn in list(_activity_listeners):
        try:
            fn(ev)
        except Exception:
            pass


def _call_bridge(action: str, params: dict = None):
    if _direct_controller is not None:
        try:
            data = _direct_controller.handle_action(action, params or {})
            return {"ok": True, "data": data}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    return bridge.call(action, params)


TOOLS = [
    # --- Standalone Deep Site Testing Tools ---
    {
        "name": "site_full_audit",
        "description": (
            "Run a comprehensive overview audit of a website: HTTP status, latency, redirect chain, "
            "TLS certificate info, security headers (CSP, HSTS, X-Frame-Options, etc.), cookie flags, "
            "tech stack detection, robots.txt, and sitemap.xml."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Target website URL (e.g. https://example.com)"},
                "timeout": {"type": "number", "description": "Timeout in seconds (default 10)"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "site_crawl_and_extract",
        "description": (
            "Crawl same-origin pages and JavaScript bundles to map links, HTML forms/inputs, "
            "API routes (/api/*, /v1/*, /graphql), broken pages (4xx/5xx), and exposed sourcemaps."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Starting URL to crawl"},
                "max_pages": {"type": "integer", "description": "Maximum pages to visit (1-30, default 8)"},
                "inspect_js": {"type": "boolean", "description": "Also inspect linked JS bundles for API endpoints (default true)"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "site_route_scan",
        "description": (
            "Multi-threaded route and endpoint scanner with automatic SPA soft-404 calibration. "
            "Discovers active routes, API docs, health endpoints, and config files."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Target origin URL"},
                "preset": {
                    "type": "string",
                    "enum": ["quick", "api", "web", "dirsearch"],
                    "description": "Route preset list (default: quick)",
                },
                "custom_paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional explicit list of paths to test instead of preset",
                },
                "threads": {"type": "integer", "description": "Worker threads (1-32, default 12)"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "site_http_request",
        "description": (
            "Send a custom HTTP request (GET, POST, PUT, PATCH, DELETE, OPTIONS) with custom headers, "
            "query parameters, or JSON/raw body to test API endpoints directly."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "method": {"type": "string", "description": "HTTP method (default GET)"},
                "headers": {"type": "object", "description": "Optional HTTP headers map"},
                "query_params": {"type": "object", "description": "Optional URL query parameters"},
                "json_body": {"type": "object", "description": "Optional JSON request payload"},
                "body": {"type": "string", "description": "Optional raw string payload"},
                "use_local_proxy": {"type": "boolean", "description": "Route through WebTools proxy 127.0.0.1:8085 (default false)"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "site_test_parameter_resilience",
        "description": (
            "Test an endpoint parameter with boundary values, empty/long strings, numbers, Unicode, "
            "and reflection canaries to uncover 5xx server crashes, verbose stack traces, or unescaped HTML reflection."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Endpoint URL"},
                "method": {"type": "string", "description": "HTTP method (GET or POST)"},
                "param_name": {"type": "string", "description": "Parameter name to test"},
                "location": {
                    "type": "string",
                    "enum": ["query", "json", "form"],
                    "description": "Where to send the parameter (default: query)",
                },
                "headers": {"type": "object", "description": "Optional headers (e.g. Authorization)"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "site_check_cors_and_methods",
        "description": "Inspect allowed HTTP methods (OPTIONS) and verify CORS Access-Control-Allow-* headers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Target URL or API endpoint"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "site_inspect_jwt",
        "description": "Decode a JWT token to inspect header, claims, expiration status, and algorithm configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "token": {"type": "string", "description": "JWT string (header.payload.signature)"},
            },
            "required": ["token"],
        },
    },
    # --- Live WebTools Browser & Proxy GUI Tools ---
    {
        "name": "browser_status",
        "description": "Get live status of WebTools Browser GUI: open tabs, active URL, proxy state, captured traffic count.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "browser_navigate",
        "description": "Navigate the live WebTools Browser to a URL (in current or new tab) and optionally enable the proxy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Destination URL"},
                "new_tab": {"type": "boolean", "description": "Open in a new tab (default false)"},
                "wait_ms": {"type": "integer", "description": "Milliseconds to wait after navigation (default 1500)"},
                "enable_proxy": {"type": "boolean", "description": "Optional: turn MITM proxy on/off before navigating"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "browser_extract_dom",
        "description": (
            "Extract live rendered DOM state from the active browser tab: title, forms, inputs, buttons, "
            "links, external scripts, meta tags, storage keys, visible text, and optional raw HTML."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_html": {"type": "boolean", "description": "Include outerHTML snippet (default false)"},
                "max_html_chars": {"type": "integer", "description": "Max HTML characters if include_html is true (default 15000)"},
            },
        },
    },
    {
        "name": "browser_interact",
        "description": "Interact with UI elements in the active browser tab: click an element, fill an input, or submit a form.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["click", "fill", "submit"], "description": "Interaction type"},
                "selector": {"type": "string", "description": "CSS selector of target element"},
                "value": {"type": "string", "description": "Text value when op is 'fill'"},
            },
            "required": ["op", "selector"],
        },
    },
    {
        "name": "browser_eval_js",
        "description": "Execute custom JavaScript inside the active WebTools Browser tab and return the result.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "JavaScript expression or IIFE returning a JSON-serializable value"},
            },
            "required": ["script"],
        },
    },
    {
        "name": "browser_screenshot",
        "description": "Capture a live PNG screenshot of the active WebTools Browser tab.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "save_path": {"type": "string", "description": "Optional file path to save the PNG on disk"},
                "return_base64": {"type": "boolean", "description": "Return inline image to the AI model (default true if no save_path)"},
            },
        },
    },
    {
        "name": "browser_console_logs",
        "description": "Read JavaScript console logs/errors captured from the live WebTools Browser tabs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clear": {"type": "boolean", "description": "Clear log buffer after reading (default false)"},
            },
        },
    },
    {
        "name": "browser_cookies",
        "description": "List or set cookies in the live WebTools Browser profile.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "set"], "description": "list or set"},
                "domain": {"type": "string", "description": "Domain filter (for list) or cookie domain (for set)"},
                "name": {"type": "string", "description": "Cookie name (for set)"},
                "value": {"type": "string", "description": "Cookie value (for set)"},
                "path": {"type": "string", "description": "Cookie path (default '/')"},
                "secure": {"type": "boolean"},
                "httpOnly": {"type": "boolean"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "proxy_traffic",
        "description": "Query HTTP/HTTPS traffic captured by the WebTools proxy or inspect a specific request/response by fid.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fid": {"type": "string", "description": "Optional specific flow ID to get full headers & body"},
                "url_filter": {"type": "string", "description": "Substring filter on URL"},
                "method": {"type": "string", "description": "Filter by HTTP method (GET, POST, etc.)"},
                "limit": {"type": "integer", "description": "Max entries to return (default 50)"},
            },
        },
    },
    {
        "name": "browser_tabs",
        "description": "Manage WebTools Browser tabs and navigation history: list, switch, close, reload, back, or forward.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cmd": {"type": "string", "enum": ["list", "switch", "close", "reload", "back", "forward"]},
                "index": {"type": "integer", "description": "Tab index for switch/close"},
            },
            "required": ["cmd"],
        },
    },
    {
        "name": "studio_workspace",
        "description": (
            "Full access to WebTools Studio: list cached JS/HTML/CSS/JSON files, read file source code, "
            "search text across all captured site files, open a URL in the Studio GUI editor, "
            "inject modified code live (syncing the Studio editor UI), reset an injection, or dump cached site files to disk."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {
                    "type": "string",
                    "enum": ["list", "read", "search", "open_in_ui", "inject", "reset", "dump_site"],
                    "description": "Studio operation",
                },
                "url": {"type": "string", "description": "Target resource URL (for read, open_in_ui, inject, reset)"},
                "url_filter": {"type": "string", "description": "Substring filter for list/search/dump_site"},
                "query": {"type": "string", "description": "Search text across all cached site files (for search)"},
                "body": {"type": "string", "description": "Replacement file code (for inject)"},
                "open_in_studio": {"type": "boolean", "description": "Also focus file in Studio GUI editor when injecting"},
                "offset": {"type": "integer", "description": "Character offset when reading large files (default 0)"},
                "max_chars": {"type": "integer", "description": "Max characters to read (default 25000)"},
                "target_dir": {"type": "string", "description": "Destination folder on disk (for dump_site)"},
            },
            "required": ["op"],
        },
    },
    {
        "name": "network_suite",
        "description": (
            "Full access to WebTools Network Suite: clear traffic logs, send requests through the Network Composer "
            "(attaching live browser cookies), or configure proxy-level Cookie Wire Rules (URL overrides, replacements, "
            "and stripping HttpOnly/Secure/SameSite flags)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["clear_logs", "composer_send", "cookie_wire_rule"]},
                "method": {"type": "string", "description": "HTTP method for composer_send"},
                "url": {"type": "string", "description": "Request URL for composer_send"},
                "headers_raw": {"type": "string", "description": "Newline-separated headers for composer_send"},
                "body": {"type": "string", "description": "Request body for composer_send"},
                "attach_cookies": {"type": "boolean", "description": "Attach live browser cookies in composer_send (default true)"},
                "sub": {"type": "string", "enum": ["list", "add_url", "add_replace", "set_strip_flags", "clear"]},
                "url_pattern": {"type": "string"},
                "cookie": {"type": "string"},
                "search": {"type": "string"},
                "replace": {"type": "string"},
                "strip_httponly": {"type": "boolean"},
                "strip_secure": {"type": "boolean"},
                "strip_samesite": {"type": "boolean"},
            },
            "required": ["op"],
        },
    },
    {
        "name": "autopatch_rules",
        "description": (
            "Manage Smart Auto-Patcher rules with live Network Suite UI sync: list, add, remove, clear, or toggle master switch "
            "(supports smart_case, exact, ignore_case, regex, request/response/headers scope, and HTTP status overrides)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["list", "add", "remove", "toggle_master", "clear"]},
                "rule_id": {"type": "string", "description": "Rule ID (for remove)"},
                "enabled": {"type": "boolean", "description": "Master state (for toggle_master)"},
                "search": {"type": "string"},
                "replace": {"type": "string"},
                "mode": {"type": "string", "enum": ["smart_case", "exact", "ignore_case", "regex"]},
                "scope": {"type": "string", "enum": ["response", "request", "both", "headers", "all"]},
                "boundary": {"type": "string", "enum": ["anywhere", "token", "json_str"]},
                "ctype_filter": {"type": "string", "enum": ["all", "json"]},
                "url_pattern": {"type": "string"},
                "status_override": {"type": "integer"},
            },
            "required": ["op"],
        },
    },
    {
        "name": "intercept_queue",
        "description": (
            "Control Live Intercept Queue & Rules: add/remove pause/block rules (live_req, live_res, block), "
            "inspect currently paused HTTP packets, modify body/headers/status on the fly and release them, or release all."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {
                    "type": "string",
                    "enum": ["list_queue", "add_rule", "remove_rule", "clear_rules", "release_packet", "release_all"],
                },
                "url_pattern": {"type": "string", "description": "URL substring or wildcard pattern for add_rule/remove_rule"},
                "rule_action": {"type": "string", "enum": ["live_req", "live_res", "block"]},
                "fid": {"type": "string", "description": "Paused packet flow ID for release_packet"},
                "decision": {"type": "string", "enum": ["send", "block"], "description": "Forward ('send') or drop ('block')"},
                "new_body": {"type": "string", "description": "Optional modified payload body when forwarding"},
                "new_headers": {"type": "object", "description": "Optional modified headers dict when forwarding"},
                "new_status": {"type": "integer", "description": "Optional modified HTTP status code when forwarding response"},
            },
            "required": ["op"],
        },
    },
    {
        "name": "gui_windows",
        "description": (
            "Control WebTools GUI windows and Site Path Scanner window: open/focus any tool window "
            "(studio, network, autopatch, cookies, scanner, intercept, devtools), switch UI theme, "
            "trigger passive endpoint extraction in Scanner UI, or read Scanner UI results."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["open_window", "set_theme", "scanner_passive", "scanner_results"]},
                "window": {
                    "type": "string",
                    "enum": ["studio", "network", "autopatch", "cookies", "scanner", "intercept", "devtools"],
                },
                "theme": {"type": "string", "description": "Theme name (e.g. theme-standard, theme-cyber-pink, theme-ocean-hybrid)"},
            },
            "required": ["op"],
        },
    },
]

PROMPTS = [
    {
        "name": "deep_website_test",
        "description": "Complete multi-stage website QA, frontend, API, and configuration test plan.",
        "arguments": [
            {"name": "url", "description": "Target website URL to test thoroughly", "required": True},
        ],
    }
]


def execute_tool(name: str, args: dict):
    args = args or {}
    if name == "site_full_audit":
        return audit_site_overview(args["url"], timeout=float(args.get("timeout", 10.0)))

    elif name == "site_crawl_and_extract":
        return crawl_and_analyze_assets(
            args["url"],
            max_pages=int(args.get("max_pages", 8)),
            inspect_js=bool(args.get("inspect_js", True)),
        )

    elif name == "site_route_scan":
        return scan_site_routes(
            args["url"],
            preset=args.get("preset", "quick"),
            custom_paths=args.get("custom_paths"),
            threads=int(args.get("threads", 12)),
        )

    elif name == "site_http_request":
        return send_custom_http(
            url=args["url"],
            method=args.get("method", "GET"),
            headers=args.get("headers"),
            query_params=args.get("query_params"),
            body=args.get("body"),
            json_body=args.get("json_body"),
            use_local_proxy=bool(args.get("use_local_proxy", False)),
        )

    elif name == "site_test_parameter_resilience":
        return test_endpoint_resilience(
            url=args["url"],
            method=args.get("method", "GET"),
            param_name=args.get("param_name", ""),
            location=args.get("location", "query"),
            headers=args.get("headers"),
        )

    elif name == "site_check_cors_and_methods":
        return check_cors_and_http_methods(args["url"])

    elif name == "site_inspect_jwt":
        return inspect_jwt_token(args["token"])

    elif name == "browser_status":
        return _call_bridge("status")

    elif name == "browser_navigate":
        return _call_bridge("navigate", args)

    elif name == "browser_extract_dom":
        return _call_bridge("extract_dom", args)

    elif name == "browser_interact":
        return _call_bridge("interact", args)

    elif name == "browser_eval_js":
        return _call_bridge("eval_js", args)

    elif name == "browser_screenshot":
        return _call_bridge("screenshot", args)

    elif name == "browser_console_logs":
        return _call_bridge("console_logs", args)

    elif name == "browser_cookies":
        act = args.get("action", "list")
        if act == "list":
            return _call_bridge("get_cookies", {"domain": args.get("domain", "")})
        return _call_bridge("set_cookie", args)

    elif name == "proxy_traffic":
        if args.get("fid"):
            return _call_bridge("get_request_detail", {"fid": args["fid"]})
        return _call_bridge(
            "get_traffic",
            {
                "url_filter": args.get("url_filter", ""),
                "method": args.get("method", ""),
                "limit": int(args.get("limit", 50)),
            },
        )

    elif name == "browser_tabs":
        return _call_bridge("tab_action", args)

    elif name == "studio_workspace":
        if args.get("op") == "inject":
            return _call_bridge(
                "inject_response",
                {
                    "url": args["url"],
                    "body": args.get("body", ""),
                    "enabled": True,
                    "open_in_studio": bool(args.get("open_in_studio", False)),
                },
            )
        return _call_bridge("studio_action", args)

    elif name == "network_suite":
        return _call_bridge("network_action", args)

    elif name == "autopatch_rules":
        return _call_bridge("autopatch_manage", args)

    elif name == "intercept_queue":
        return _call_bridge("intercept_action", args)

    elif name == "gui_windows":
        return _call_bridge("gui_control", args)

    raise ValueError(f"Unknown tool: {name}")


def format_tool_result(name: str, raw_result):
    if name == "browser_screenshot" and isinstance(raw_result, dict) and raw_result.get("ok"):
        data = raw_result.get("data") or {}
        b64 = data.get("png_base64")
        meta = {k: v for k, v in data.items() if k != "png_base64"}
        content = [{"type": "text", "text": json.dumps(meta, ensure_ascii=False, indent=2)}]
        if b64:
            content.append({"type": "image", "data": b64, "mimeType": "image/png"})
        return {"content": content, "isError": False}

    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(raw_result, ensure_ascii=False, indent=2),
            }
        ],
        "isError": False,
    }


def handle_jsonrpc_message(msg: dict):
    """Processes a single JSON-RPC 2.0 message and returns response dict or None for notifications."""
    method = msg.get("method", "")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id
    if msg_id is None:
        if method:
            _emit_activity(method, "Client notification", True)
        return None

    try:
        if method == "initialize":
            client_info = params.get("clientInfo") or {}
            client_label = f"{client_info.get('name', 'AI Client')} {client_info.get('version', '')}".strip()
            _emit_activity("initialize", f"Connected: {client_label}", True)
            client_proto = params.get("protocolVersion", SUPPORTED_PROTOCOL_VERSIONS[0])
            negotiated = client_proto if client_proto in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
            result = {
                "protocolVersion": negotiated,
                "capabilities": {
                    "tools": {"listChanged": False},
                    "prompts": {"listChanged": False},
                    "resources": {"listChanged": False},
                },
                "serverInfo": SERVER_INFO,
            }
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}

        elif method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        elif method == "tools/list":
            _emit_activity("tools/list", f"Exposed {len(TOOLS)} tools", True)
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

        elif method == "tools/call":
            t_name = params.get("name", "")
            t_args = params.get("arguments") or {}
            arg_preview = json.dumps(t_args, ensure_ascii=False)[:140]
            try:
                out = execute_tool(t_name, t_args)
                is_ok = not (isinstance(out, dict) and out.get("ok") is False)
                _emit_activity(f"tool:{t_name}", arg_preview, is_ok)
                res = format_tool_result(t_name, out)
            except Exception as tool_exc:
                _emit_activity(f"tool:{t_name}", f"ERROR: {tool_exc}", False)
                res = {
                    "content": [{"type": "text", "text": f"Tool execution error: {tool_exc}"}],
                    "isError": True,
                }
            return {"jsonrpc": "2.0", "id": msg_id, "result": res}

        elif method == "prompts/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": PROMPTS}}

        elif method == "prompts/get":
            p_name = params.get("name")
            p_args = params.get("arguments") or {}
            if p_name == "deep_website_test":
                url = p_args.get("url", "https://example.com")
                prompt_text = (
                    f"Perform an exhaustive end-to-end test of {url} using the WebTools MCP tools:\n"
                    "1. Call `site_full_audit` to check HTTP/TLS, headers, cookies, and tech stack.\n"
                    "2. Call `site_crawl_and_extract` to map pages, forms, JS bundles, and API endpoints.\n"
                    "3. Call `site_route_scan` to discover unlinked routes, docs, and health endpoints.\n"
                    "4. Call `site_check_cors_and_methods` on discovered API routes.\n"
                    "5. Call `site_test_parameter_resilience` on query/form/API parameters to check error handling.\n"
                    "6. If `browser_status` shows the live WebTools Browser is running, open the site via "
                    "`browser_navigate` (with `enable_proxy: true`), inspect rendered UI with `browser_extract_dom`, "
                    "check `browser_console_logs` for JS errors, test interactive flows with `browser_interact`, "
                    "and inspect captured API calls via `proxy_traffic`.\n"
                    "7. Summarize findings organized by severity, performance, broken flows, and actionable fixes."
                )
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "description": f"Deep website test plan for {url}",
                        "messages": [
                            {"role": "user", "content": {"type": "text", "text": prompt_text}}
                        ],
                    },
                }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": f"Unknown prompt: {p_name}"},
            }

        elif method == "resources/list":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "resources": [
                        {
                            "uri": "webtools://status",
                            "name": "WebTools Live Browser Status",
                            "description": "Current connection state of the WebTools GUI Browser & Proxy",
                            "mimeType": "application/json",
                        }
                    ]
                },
            }

        elif method == "resources/read":
            uri = params.get("uri", "")
            if uri == "webtools://status":
                st = _call_bridge("status")
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "contents": [
                            {
                                "uri": uri,
                                "mimeType": "application/json",
                                "text": json.dumps(st, ensure_ascii=False, indent=2),
                            }
                        ]
                    },
                }
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32602, "message": f"Unknown resource URI: {uri}"},
            }

        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32603, "message": str(exc)},
        }


def run_stdio_server():
    """Runs MCP over standard input/output (newline-delimited JSON-RPC 2.0)."""
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            continue

        if isinstance(msg, list):
            responses = [r for item in msg if (r := handle_jsonrpc_message(item)) is not None]
            if responses:
                sys.stdout.write(json.dumps(responses, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        elif isinstance(msg, dict):
            resp = handle_jsonrpc_message(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()


class McpHttpDaemon:
    """Controllable background Streamable HTTP MCP Server for GUI & CLI use."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8766):
        self.host = host
        self.port = int(port)
        self.server = None
        self.thread = None
        self.last_error = ""

    @property
    def is_running(self) -> bool:
        return self.server is not None

    @property
    def endpoint_url(self) -> str:
        return f"http://{self.host}:{self.port}/mcp"

    def _build_handler(self):
        daemon = self

        class MCPHTTPHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _send_cors(self):
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Mcp-Session-Id, Authorization")

            def do_OPTIONS(self):
                self.send_response(204)
                self._send_cors()
                self.end_headers()

            def do_DELETE(self):
                self.send_response(204)
                self._send_cors()
                self.end_headers()

            def do_GET(self):
                accept = (self.headers.get("Accept") or "").lower()
                if self.path == "/mcp" and "text/event-stream" in accept and "application/json" not in accept:
                    # Streamable HTTP spec: 405 when standalone GET SSE stream is not needed
                    self.send_response(405)
                    self._send_cors()
                    self.end_headers()
                    return
                if self.path in ("/", "/health", "/mcp"):
                    body = json.dumps({
                        "ok": True,
                        "server": SERVER_INFO,
                        "tools_count": len(TOOLS),
                        "endpoint": daemon.endpoint_url,
                    }, ensure_ascii=False).encode("utf-8")
                    self.send_response(200)
                    self._send_cors()
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self._send_cors()
                self.end_headers()

            def do_POST(self):
                if self.path not in ("/mcp", "/"):
                    self.send_response(404)
                    self._send_cors()
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except Exception:
                    self.send_response(400)
                    self._send_cors()
                    self.end_headers()
                    return

                if isinstance(payload, list):
                    out = [r for item in payload if (r := handle_jsonrpc_message(item)) is not None]
                    if not out:
                        self.send_response(202)
                        self._send_cors()
                        self.end_headers()
                        return
                    raw_out = json.dumps(out, ensure_ascii=False).encode("utf-8")
                else:
                    resp = handle_jsonrpc_message(payload)
                    if resp is None:
                        self.send_response(202)
                        self._send_cors()
                        self.end_headers()
                        return
                    raw_out = json.dumps(resp, ensure_ascii=False).encode("utf-8")

                self.send_response(200)
                self._send_cors()
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw_out)))
                self.end_headers()
                self.wfile.write(raw_out)

        return MCPHTTPHandler

    def start(self, host: str = None, port: int = None, auto_fallback: bool = True) -> bool:
        if self.server is not None:
            self.stop()

        if host is not None:
            self.host = host
        if port is not None:
            self.port = int(port)

        handler_cls = self._build_handler()
        candidates = [self.port] + (list(range(self.port + 1, self.port + 15)) if auto_fallback else [])
        for cand in candidates:
            try:
                srv = ThreadingHTTPServer((self.host, cand), handler_cls)
                srv.daemon_threads = True
                self.server = srv
                self.port = cand
                self.last_error = ""
                self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
                self.thread.start()
                _emit_activity("server/start", f"Listening on {self.endpoint_url}", True)
                return True
            except OSError as exc:
                self.last_error = str(exc)

        _emit_activity("server/error", f"Port bind failed: {self.last_error}", False)
        return False

    def stop(self):
        if self.server is not None:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:
                pass
            self.server = None
            self.thread = None
            _emit_activity("server/stop", "MCP HTTP server stopped", True)


def run_http_server(host: str = "127.0.0.1", port: int = 8766):
    """Runs MCP over Streamable HTTP in blocking mode (CLI)."""
    daemon = McpHttpDaemon(host=host, port=port)
    if not daemon.start(host=host, port=port, auto_fallback=False):
        sys.stderr.write(f"[WebTools MCP] Failed to bind {host}:{port}: {daemon.last_error}\n")
        sys.exit(1)
    sys.stderr.write(f"[WebTools MCP] Streamable HTTP listening on {daemon.endpoint_url}\n")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        daemon.stop()


def main():
    parser = argparse.ArgumentParser(description="WebTools AI Site-Testing MCP Server")
    parser.add_argument("--http", action="store_true", help="Run over Streamable HTTP instead of stdio")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8766, help="HTTP bind port (default 8766)")
    args = parser.parse_args()

    if args.http:
        run_http_server(args.host, args.port)
    else:
        run_stdio_server()


if __name__ == "__main__":
    main()
