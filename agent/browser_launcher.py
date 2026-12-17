"""Open the local UI once the correct JH CP server is ready."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import webbrowser

LOCAL_URL = "http://127.0.0.1:8000"


def open_when_ready(url: str = LOCAL_URL, max_wait_seconds: float = 90.0) -> bool:
    """Poll the health endpoint; do not open a dead URL or unrelated server."""
    deadline = time.monotonic() + max_wait_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url.rstrip("/") + "/api/health", timeout=1.0) as response:
                data = json.load(response)
            if data.get("status") == "ok" and set(data.get("by_domain", {})) == {"lubricants", "battery"}:
                return bool(webbrowser.open(url, new=2))
        except (OSError, ValueError, TypeError, urllib.error.URLError):
            pass  # Server may still be starting.
        time.sleep(0.5)
    return False
