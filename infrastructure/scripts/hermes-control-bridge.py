#!/usr/bin/env python3
"""
Allowlisted systemd control bridge for host-installed hermes-gateway.service.
Listens only for authenticated requests from Docker internal network (UFW restricted).
"""
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import subprocess

SERVICE_NAME = "hermes-gateway.service"
AUTH_TOKEN = os.environ.get("HERMES_CONTROL_TOKEN", "")
ALLOWED_ACTIONS = {"start", "stop", "restart"}


class Handler(BaseHTTPRequestHandler):
    def _authorized(self) -> bool:
        if not AUTH_TOKEN:
            return False
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        return hmac.compare_digest(auth[7:], AUTH_TOKEN)

    def _send(self, code: int, body: dict) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self._authorized():
            return self._send(401, {"detail": "Unauthorized"})
        if self.path != "/status":
            return self._send(404, {"detail": "Not found"})
        res = subprocess.run(["systemctl", "--user", "is-active", SERVICE_NAME], capture_output=True, text=True)
        state = res.stdout.strip() or "unknown"
        return self._send(200, {"name": SERVICE_NAME, "status": "running" if state == "active" else state, "image": "hermes-agent (host systemd)"})

    def do_POST(self):
        if not self._authorized():
            return self._send(401, {"detail": "Unauthorized"})
        action = self.path.lstrip("/")
        if action not in ALLOWED_ACTIONS:
            return self._send(400, {"detail": f"Unsupported action: {action}"})
        res = subprocess.run(["systemctl", "--user", action, SERVICE_NAME], capture_output=True, text=True)
        if res.returncode != 0:
            return self._send(500, {"detail": res.stderr.strip() or "systemctl failed"})
        st = subprocess.run(["systemctl", "--user", "is-active", SERVICE_NAME], capture_output=True, text=True)
        return self._send(200, {"service": SERVICE_NAME, "action": action, "status": st.stdout.strip()})


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 9191), Handler).serve_forever()
