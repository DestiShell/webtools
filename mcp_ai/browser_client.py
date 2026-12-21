import os
import requests


BRIDGE_HOST = os.environ.get("WEBTOOLS_BRIDGE_HOST", "127.0.0.1")
BRIDGE_PORT = int(os.environ.get("WEBTOOLS_BRIDGE_PORT", "8765"))
BASE_URL = f"http://{BRIDGE_HOST}:{BRIDGE_PORT}"


class BrowserBridgeClient:
    """HTTP client communicating with the live WebTools Browser GUI bridge."""

    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.trust_env = False

    def is_alive(self) -> bool:
        try:
            r = self.session.get(f"{self.base_url}/health", timeout=1.5)
            return r.status_code == 200 and r.json().get("ok") is True
        except Exception:
            return False

    def call(self, action: str, params: dict = None, timeout: float = 20.0) -> dict:
        if not self.is_alive():
            return {
                "ok": False,
                "browser_running": False,
                "error": (
                    "WebTools Browser GUI is not running on "
                    f"{self.base_url}. Start `python main.py` for live browser tools, "
                    "or use the standalone `site_*` testing tools directly."
                ),
            }
        try:
            r = self.session.post(
                f"{self.base_url}/rpc",
                json={"action": action, "params": params or {}},
                timeout=timeout,
            )
            payload = r.json()
            if not payload.get("ok"):
                return {"ok": False, "error": payload.get("error", "Unknown bridge error")}
            return {"ok": True, "data": payload.get("data")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
