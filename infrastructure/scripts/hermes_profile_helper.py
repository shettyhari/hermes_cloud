"""
Apply settings to one Hermes profile in a single process (each `hermes` CLI call costs ~20 s
on a small server, so the control bridge batches everything through this helper).

Run with Hermes' own interpreter and HERMES_HOME pointing at the profile directory:

    HERMES_HOME=~/.hermes/profiles/<name> <hermes-python> -I hermes_profile_helper.py < request.json

Request JSON (every field optional):
    {
      "config":     {"model.provider": "openai", "model.default": "gpt-4o-mini"},
      "env":        {"OPENAI_API_KEY": "sk-..."},
      "env_unset":  ["ANTHROPIC_API_KEY"],
      "soul":       "You are ...",
      "read":       true
    }

Prints one JSON line: {"ok": true, "applied": [...], "state": {...}} or {"ok": false, "error": "..."}.
Secret values are never printed: "state" lists env key names only.
"""
import contextlib
import io
import json
import os
import sys

HERMES_ROOT = os.environ.get("HERMES_AGENT_ROOT", os.path.expanduser("~/.hermes/hermes-agent"))


def _bootstrap() -> None:
    for var in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
        os.environ.pop(var, None)
    sys.path.insert(0, HERMES_ROOT)
    sys._hermes_pin_default_home = True  # same pin the official launcher sets
    import hermes_bootstrap  # noqa: F401


def _quiet(fn, *args):
    """Hermes config helpers print progress and may SystemExit on invalid input."""
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            fn(*args)
    except SystemExit:
        raise ValueError(out.getvalue().strip() or "refused by Hermes")
    return out.getvalue()


def main() -> int:
    req = json.load(sys.stdin)
    home = os.environ.get("HERMES_HOME", "")
    if not home or not os.path.isdir(home):
        print(json.dumps({"ok": False, "error": f"profile home not found: {home}"}))
        return 1

    _bootstrap()
    from hermes_cli.config import (
        get_env_path,
        load_config,
        remove_env_value,
        set_config_value,
    )

    applied = []
    try:
        for key, value in (req.get("config") or {}).items():
            _quiet(set_config_value, key, str(value))
            applied.append(key)
        for key, value in (req.get("env") or {}).items():
            _quiet(set_config_value, key, str(value))
            applied.append(key)
        for key in req.get("env_unset") or []:
            _quiet(remove_env_value, key)
            applied.append(f"-{key}")
        if req.get("soul") is not None:
            with open(os.path.join(home, "SOUL.md"), "w", encoding="utf-8") as fh:
                fh.write(req["soul"])
            applied.append("SOUL.md")
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)[:500], "applied": applied}))
        return 1

    state = {}
    if req.get("read", True):
        cfg = load_config() or {}
        model = cfg.get("model") if isinstance(cfg.get("model"), dict) else {"default": cfg.get("model")}
        env_keys = []
        env_path = get_env_path()
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    env_keys.append(line.split("=", 1)[0].replace("export ", "").strip())
        soul_path = os.path.join(home, "SOUL.md")
        state = {
            "model": model.get("default"),
            "provider": model.get("provider"),
            "base_url": model.get("base_url"),
            "env_keys": sorted(env_keys),
            "soul": open(soul_path, encoding="utf-8").read() if os.path.isfile(soul_path) else "",
        }
    print(json.dumps({"ok": True, "applied": applied, "state": state}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
