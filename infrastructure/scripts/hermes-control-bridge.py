#!/usr/bin/env python3
"""
Allowlisted control bridge for the host-installed Hermes gateway (hermes-gateway.service).

Runs on the host as the Hermes user and listens only for authenticated requests from the
Docker internal network (UFW restricted). Exposes:

  GET  /status                   gateway service state
  POST /start | /stop | /restart gateway lifecycle
  GET  /profiles                 profiles on disk + profiles the gateway serves
  POST /profiles/create          {"name", "description", "apply": {...}}
  POST /profiles/apply           {"name", "apply": {...}}   ("default" allowed)
  POST /profiles/delete          {"name"}                   ("default" refused)

"apply" is passed to hermes_profile_helper.py (see that file for the format). Profile names
are strictly validated; nothing from the request reaches a shell.
"""
import glob
import hmac
import json
import os
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

SERVICE_NAME = "hermes-gateway.service"
AUTH_TOKEN = os.environ.get("HERMES_CONTROL_TOKEN", "")
ALLOWED_ACTIONS = {"start", "stop", "restart"}

HOME = os.path.expanduser("~")
HERMES_HOME = os.environ.get("HERMES_ROOT_HOME", os.path.join(HOME, ".hermes"))
HERMES_BIN = os.environ.get("HERMES_BIN", os.path.join(HOME, ".local", "bin", "hermes"))
HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hermes_profile_helper.py")
PROFILE_NAME_RE = re.compile(r"^[a-z][a-z0-9]{2,40}$")
MAX_BODY = 256 * 1024

_profile_locks: dict = {}
_locks_guard = threading.Lock()


def _lock_for(name: str) -> threading.Lock:
    with _locks_guard:
        return _profile_locks.setdefault(name, threading.Lock())


def _hermes_python() -> str:
    explicit = os.environ.get("HERMES_PYTHON")
    if explicit:
        return explicit
    found = sorted(glob.glob(os.path.join(HERMES_HOME, "tools", "python-*", "bin", "python3")))
    if not found:
        raise RuntimeError("Hermes Python interpreter not found")
    return found[-1]


def _profile_home(name: str) -> str:
    return HERMES_HOME if name == "default" else os.path.join(HERMES_HOME, "profiles", name)


def _hermes_env() -> dict:
    env = dict(os.environ)
    env["PATH"] = os.path.join(HOME, ".local", "bin") + os.pathsep + env.get("PATH", "")
    env.pop("HERMES_HOME", None)
    return env


def _run_helper(name: str, apply: dict) -> dict:
    env = _hermes_env()
    env["HERMES_HOME"] = _profile_home(name)
    res = subprocess.run(
        [_hermes_python(), "-I", HELPER],
        input=json.dumps(apply or {}),
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        cwd=HOME,
    )
    lines = [ln for ln in res.stdout.strip().splitlines() if ln.startswith("{")]
    if not lines:
        raise RuntimeError((res.stderr or res.stdout or "helper produced no output").strip()[-500:])
    out = json.loads(lines[-1])
    if not out.get("ok"):
        raise RuntimeError(out.get("error") or "helper failed")
    return out


def _served_profiles() -> list:
    try:
        with open(os.path.join(HERMES_HOME, "gateway_state.json"), encoding="utf-8") as fh:
            return json.load(fh).get("served_profiles") or []
    except Exception:
        return []


def _list_profiles() -> list:
    names = ["default"]
    pdir = os.path.join(HERMES_HOME, "profiles")
    if os.path.isdir(pdir):
        names += sorted(
            n for n in os.listdir(pdir) if not n.startswith(".") and os.path.isdir(os.path.join(pdir, n))
        )
    return names


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # keep request bodies (API keys) out of the journal
        return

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

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise ValueError("request too large")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON object expected")
        return data

    def _service_state(self) -> str:
        res = subprocess.run(["systemctl", "--user", "is-active", SERVICE_NAME], capture_output=True, text=True)
        return res.stdout.strip() or "unknown"

    def do_GET(self):
        if not self._authorized():
            return self._send(401, {"detail": "Unauthorized"})
        if self.path == "/status":
            state = self._service_state()
            return self._send(200, {
                "name": SERVICE_NAME,
                "status": "running" if state == "active" else state,
                "image": "hermes-agent (host systemd)",
            })
        if self.path == "/profiles":
            return self._send(200, {"profiles": _list_profiles(), "served": _served_profiles()})
        return self._send(404, {"detail": "Not found"})

    def do_POST(self):
        if not self._authorized():
            return self._send(401, {"detail": "Unauthorized"})
        path = self.path.rstrip("/")
        try:
            if path.startswith("/profiles/"):
                return self._profiles(path[len("/profiles/"):], self._body())
            action = path.lstrip("/")
            if action not in ALLOWED_ACTIONS:
                return self._send(400, {"detail": f"Unsupported action: {action}"})
            res = subprocess.run(["systemctl", "--user", action, SERVICE_NAME], capture_output=True, text=True)
            if res.returncode != 0:
                return self._send(500, {"detail": res.stderr.strip() or "systemctl failed"})
            return self._send(200, {"service": SERVICE_NAME, "action": action, "status": self._service_state()})
        except ValueError as exc:
            return self._send(400, {"detail": str(exc)})
        except subprocess.TimeoutExpired:
            return self._send(504, {"detail": "Hermes command timed out"})
        except Exception as exc:  # noqa: BLE001 - report, never crash the bridge
            return self._send(500, {"detail": str(exc)[:500]})

    def _profiles(self, op: str, body: dict):
        name = str(body.get("name") or "")
        if name != "default" and not PROFILE_NAME_RE.match(name):
            raise ValueError("invalid profile name")
        apply = body.get("apply") or {}
        if not isinstance(apply, dict):
            raise ValueError("apply must be an object")

        with _lock_for(name):
            if op == "create":
                if name == "default":
                    raise ValueError("cannot create the default profile")
                if os.path.isdir(_profile_home(name)):
                    raise ValueError("profile already exists")
                desc = str(body.get("description") or "")[:200]
                cmd = [HERMES_BIN, "profile", "create", name, "--no-credentials", "--no-alias"]
                if desc:
                    cmd += ["--description", desc]
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=_hermes_env(), cwd=HOME)
                if res.returncode != 0 or not os.path.isdir(_profile_home(name)):
                    raise RuntimeError((res.stderr or res.stdout).strip()[-500:] or "profile create failed")
                out = _run_helper(name, apply)
                return self._send(200, {"name": name, "status": "created", **out})

            if op == "apply":
                if not os.path.isdir(_profile_home(name)):
                    return self._send(404, {"detail": "profile not found"})
                out = _run_helper(name, apply)
                return self._send(200, {"name": name, "status": "applied", **out})

            if op == "delete":
                if name == "default":
                    raise ValueError("cannot delete the default profile")
                if not os.path.isdir(_profile_home(name)):
                    return self._send(200, {"name": name, "status": "absent"})
                res = subprocess.run(
                    [HERMES_BIN, "profile", "delete", name, "-y"],
                    capture_output=True, text=True, timeout=180, env=_hermes_env(), cwd=HOME,
                )
                if res.returncode != 0:
                    raise RuntimeError((res.stderr or res.stdout).strip()[-500:] or "profile delete failed")
                return self._send(200, {"name": name, "status": "deleted"})

        return self._send(404, {"detail": "Not found"})


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


if __name__ == "__main__":
    port = int(os.environ.get("HERMES_CONTROL_PORT", "9191"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
