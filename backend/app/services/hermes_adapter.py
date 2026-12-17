import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional

import docker
from docker.errors import DockerException
import httpx
import yaml

from app.core.config import get_settings

settings = get_settings()

# Sentinel model id: Hermes answers with the profile's own configured model/provider.
HERMES_PROFILE_MODEL = "hermes-agent"


class HermesAdapterError(Exception):
    pass


class HermesAdapter:
    """
    Official Hermes Agent API Server adapter & allowlisted lifecycle controller.
    Communicates exclusively with Hermes's built-in OpenAI-compatible HTTP/SSE server
    (API_SERVER_ENABLED=true on port 8642) and inspects native memory read-only.
    """

    def __init__(self, runtime: Optional[Any] = None) -> None:
        """`runtime` (services.hermes_profiles.AgentRuntime) targets one agent's Hermes profile:
        its /p/<profile> API prefix, its own API_SERVER_KEY and its own data directory.
        Without it the adapter talks to the default profile."""
        self.base_url = settings.HERMES_API_URL.rstrip("/")
        self.api_key = settings.HERMES_API_KEY
        self.data_dir = Path(settings.HERMES_DATA_DIR)
        if runtime is not None:
            self.base_url = runtime.base_url
            self.api_key = runtime.api_key
            self.data_dir = runtime.data_dir
        self.container_name = settings.HERMES_CONTAINER_NAME

    def _headers(self, session_key: Optional[str] = None) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if session_key:
            headers["X-Session-Id"] = session_key
        return headers

    async def health_check(self) -> Dict[str, Any]:
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{self.base_url}/health", headers=self._headers())
                latency_ms = int((time.perf_counter() - start) * 1000)
                if resp.status_code != 200:
                    return {
                        "status": "error",
                        "latency_ms": latency_ms,
                        "detail": f"HTTP {resp.status_code}",
                    }
                data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                detailed = {}
                try:
                    det_resp = await client.get(f"{self.base_url}/health/detailed", headers=self._headers())
                    if det_resp.status_code == 200:
                        detailed = det_resp.json()
                except Exception:
                    pass
                return {
                    "status": "online",
                    "latency_ms": latency_ms,
                    "platform": data.get("platform", "hermes-agent"),
                    "detailed": detailed,
                }
        except Exception as exc:
            return {
                "status": "offline",
                "latency_ms": int((time.perf_counter() - start) * 1000),
                "detail": str(exc),
            }

    async def list_models(self) -> List[Dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self.base_url}/v1/models", headers=self._headers())
                if resp.status_code == 200:
                    return resp.json().get("data", [])
        except Exception:
            pass
        return []

    async def chat_completion(
        self,
        session_key: str,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = {
            "model": model or HERMES_PROFILE_MODEL,
            "messages": messages,
            "user": session_key,
            "stream": False,
        }
        start = time.perf_counter()
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{self.base_url}/v1/chat/completions",
                headers=self._headers(session_key),
                json=payload,
            )
        latency_ms = int((time.perf_counter() - start) * 1000)
        if resp.status_code >= 400:
            raise HermesAdapterError(f"Hermes API error ({resp.status_code}): {resp.text[:500]}")

        data = resp.json()
        choices = data.get("choices") or []
        content = choices[0].get("message", {}).get("content", "") if choices else ""
        usage = data.get("usage") or {}
        return {
            "content": content,
            "model": data.get("model", payload["model"]),
            "usage": {
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            },
            "latency_ms": latency_ms,
        }

    async def stream_chat_completion(
        self,
        session_key: str,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        payload = {
            "model": model or HERMES_PROFILE_MODEL,
            "messages": messages,
            "user": session_key,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        start = time.perf_counter()
        full_text: List[str] = []
        usage_data: Dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        used_model = payload["model"]

        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/v1/chat/completions",
                headers=self._headers(session_key),
                json=payload,
            ) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    raise HermesAdapterError(f"Hermes API stream error ({resp.status_code}): {body.decode(errors='ignore')[:500]}")

                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if raw == "[DONE]":
                        break
                    try:
                        chunk = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    if chunk.get("model"):
                        used_model = chunk["model"]
                    if chunk.get("usage"):
                        usage_data = {
                            "prompt_tokens": chunk["usage"].get("prompt_tokens", 0),
                            "completion_tokens": chunk["usage"].get("completion_tokens", 0),
                            "total_tokens": chunk["usage"].get("total_tokens", 0),
                        }

                    for choice in chunk.get("choices", []):
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            token = delta["content"]
                            full_text.append(token)
                            yield {"type": "token", "content": token}
                        if delta.get("tool_calls"):
                            for tc in delta["tool_calls"]:
                                fn = tc.get("function") or {}
                                if fn.get("name"):
                                    yield {"type": "tool_call", "tool_name": fn["name"]}

        yield {
            "type": "done",
            "content": "".join(full_text),
            "model": used_model,
            "usage": usage_data,
            "latency_ms": int((time.perf_counter() - start) * 1000),
        }

    # --- Allowlisted Docker Container Lifecycle (hermes-agent ONLY) ---
    def _get_hermes_container(self):
        client = docker.from_env()
        return client.containers.get(self.container_name)

    def control_container(self, action: str) -> Dict[str, Any]:
        if action not in {"start", "stop", "restart"}:
            raise HermesAdapterError(f"Unsupported action: {action}")

        if settings.HERMES_CONTROL_URL:
            try:
                with httpx.Client(timeout=20.0) as client:
                    resp = client.post(
                        f"{settings.HERMES_CONTROL_URL.rstrip('/')}/{action}",
                        headers=self._headers(),
                    )
                if resp.status_code >= 400:
                    raise HermesAdapterError(f"Host control error ({resp.status_code}): {resp.text}")
                return resp.json()
            except httpx.HTTPError as exc:
                raise HermesAdapterError(f"Host control unreachable: {exc}")

        try:
            container = self._get_hermes_container()
            if action == "start":
                container.start()
            elif action == "stop":
                container.stop(timeout=15)
            elif action == "restart":
                container.restart(timeout=15)
            container.reload()
            return {"container": self.container_name, "action": action, "status": container.status}
        except DockerException as exc:
            raise HermesAdapterError(f"Docker control failed: {exc}")

    def get_container_logs(self, tail: int = 150) -> str:
        try:
            container = self._get_hermes_container()
            logs = container.logs(tail=min(max(tail, 10), 1000), timestamps=True)
            return logs.decode("utf-8", errors="replace")
        except DockerException:
            # Fallback to native Hermes log files mounted at HERMES_DATA_DIR/logs
            for fname in ("gateway.log", "agent.log", "errors.log"):
                log_path = self.data_dir / "logs" / fname
                if log_path.is_file():
                    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                    return f"=== {fname} ===\n" + "\n".join(lines[-min(max(tail, 10), 1000):])
            return "No Hermes container or native log files found."

    def get_container_info(self) -> Dict[str, Any]:
        if settings.HERMES_CONTROL_URL:
            try:
                with httpx.Client(timeout=5.0) as client:
                    resp = client.get(f"{settings.HERMES_CONTROL_URL.rstrip('/')}/status", headers=self._headers())
                if resp.status_code == 200:
                    return resp.json()
            except Exception:
                pass

        try:
            container = self._get_hermes_container()
            attrs = container.attrs or {}
            state = attrs.get("State") or {}
            return {
                "name": container.name,
                "status": container.status,
                "started_at": state.get("StartedAt"),
                "image": attrs.get("Config", {}).get("Image"),
            }
        except DockerException as exc:
            return {"name": self.container_name, "status": "host-native", "error": str(exc)}

    # --- Native Memory, Skills & Config CRUD ---
    _ALLOWLISTED_MEMORY_ROOT_FILES = {"MEMORY.md", "USER.md", "SOUL.md"}
    _FORBIDDEN_MEMORY_FILENAMES = {"state.db", ".env"}

    def _safe_resolve(self, relative_path: str) -> Path:
        if not relative_path or "\x00" in relative_path:
            raise HermesAdapterError("Invalid memory file path")
        base = self.data_dir.resolve()
        target = (base / relative_path).resolve()
        if target == base or base not in target.parents:
            raise HermesAdapterError("Invalid memory file path")
        return target

    def _validate_memory_write_path(self, relative_path: str) -> Path:
        target = self._safe_resolve(relative_path)
        if target.name in self._FORBIDDEN_MEMORY_FILENAMES or target.name.startswith(".env") or target.suffix in {".db", ".sqlite", ".sqlite3"}:
            raise HermesAdapterError("Protected runtime files cannot be modified or deleted")
        rel = target.relative_to(self.data_dir.resolve())
        parts = rel.parts
        if len(parts) == 1 and parts[0] in self._ALLOWLISTED_MEMORY_ROOT_FILES:
            return target
        if len(parts) == 2 and parts[0] == "memories" and parts[1].endswith(".md") and not parts[1].startswith("."):
            return target
        raise HermesAdapterError(
            "Only allowlisted .md memory files (MEMORY.md, USER.md, SOUL.md, memories/*.md) can be modified or deleted"
        )

    @staticmethod
    def _extract_skill_description(content: str) -> str:
        lines = content.splitlines()
        desc = " ".join(line.strip() for line in lines[:5] if line.strip())[:240]
        return desc or "Hermes native skill"

    def _validate_skill_dir(self, name: str) -> Path:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", name):
            raise HermesAdapterError(
                "Invalid skill name; use 1-100 alphanumeric, hyphen, or underscore characters"
            )
        skills_dir = (self.data_dir / "skills").resolve()
        target = (skills_dir / name).resolve()
        if target == skills_dir or skills_dir not in target.parents:
            raise HermesAdapterError("Invalid skill path")
        return target

    def list_memory_files(self) -> List[Dict[str, Any]]:
        if not self.data_dir.exists():
            return []
        files: List[Dict[str, Any]] = []
        candidates = ["MEMORY.md", "USER.md", "SOUL.md", "config.yaml", "state.db"]
        for name in candidates:
            p = self.data_dir / name
            if p.is_file():
                stat = p.stat()
                files.append({
                    "path": name,
                    "size_bytes": stat.st_size,
                    "modified_at": stat.st_mtime,
                    "readable_text": not name.endswith(".db"),
                })
        memories_dir = self.data_dir / "memories"
        if memories_dir.is_dir():
            for p in sorted(memories_dir.glob("*.md")):
                if p.is_file():
                    stat = p.stat()
                    files.append({
                        "path": f"memories/{p.name}",
                        "size_bytes": stat.st_size,
                        "modified_at": stat.st_mtime,
                        "readable_text": True,
                    })
        return files

    def read_memory_file(self, relative_path: str) -> str:
        target = self._safe_resolve(relative_path)
        rel_parts = target.relative_to(self.data_dir.resolve()).parts
        if (
            target.name.startswith(".env")
            or target.name in {"auth.json", "config.yaml.lock"}
            or rel_parts[0] in {"profiles", "hermes-agent", "pairing", "tools"}
        ):
            # Secrets (provider/API keys) and other agents' profiles are never readable here.
            raise HermesAdapterError("This file is protected and cannot be viewed")
        if not target.is_file():
            raise HermesAdapterError("Memory file not found")
        if target.suffix == ".db":
            raise HermesAdapterError("Binary SQLite state.db cannot be viewed as plain text")
        return target.read_text(encoding="utf-8", errors="replace")

    def write_memory_file(self, relative_path: str, content: str) -> Dict[str, Any]:
        target = self._validate_memory_write_path(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        stat = target.stat()
        return {"path": relative_path, "status": "saved", "size_bytes": stat.st_size}

    def delete_memory_file(self, relative_path: str) -> Dict[str, Any]:
        target = self._validate_memory_write_path(relative_path)
        if not target.is_file():
            raise HermesAdapterError("Memory file not found")
        target.unlink()
        return {"path": relative_path, "status": "deleted"}

    def search_memory(self, query: str) -> List[Dict[str, Any]]:
        q = query.strip().lower()
        if not q or not self.data_dir.exists():
            return []
        results: List[Dict[str, Any]] = []
        for item in self.list_memory_files():
            if not item["readable_text"]:
                continue
            text = self.read_memory_file(item["path"])
            for idx, line in enumerate(text.splitlines(), start=1):
                if q in line.lower():
                    results.append({"file": item["path"], "line": idx, "snippet": line[:300]})
                    if len(results) >= 50:
                        return results
        return results

    def list_skills(self) -> List[Dict[str, Any]]:
        skills_dir = self.data_dir / "skills"
        if not skills_dir.exists():
            return []
        skills: List[Dict[str, Any]] = []
        for entry in sorted(skills_dir.iterdir()):
            if entry.is_dir():
                skill_md = entry / "SKILL.md"
                desc = ""
                if skill_md.is_file():
                    desc = self._extract_skill_description(
                        skill_md.read_text(encoding="utf-8", errors="replace")
                    )
                skills.append({
                    "name": entry.name,
                    "has_skill_md": skill_md.is_file(),
                    "description": desc or "Hermes native skill",
                    "enabled": not (entry / ".disabled").exists(),
                })
        return skills

    def read_skill(self, name: str) -> Dict[str, Any]:
        skill_dir = self._validate_skill_dir(name)
        if not skill_dir.is_dir():
            raise HermesAdapterError("Skill not found")
        skill_md = skill_dir / "SKILL.md"
        content = skill_md.read_text(encoding="utf-8", errors="replace") if skill_md.is_file() else ""
        return {
            "name": name,
            "content": content,
            "enabled": not (skill_dir / ".disabled").exists(),
        }

    def create_skill(self, name: str, content: str) -> Dict[str, Any]:
        skill_dir = self._validate_skill_dir(name)
        if skill_dir.exists():
            raise HermesAdapterError(f"Skill '{name}' already exists")
        skill_dir.mkdir(parents=True, exist_ok=False)
        (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
        return {
            "name": name,
            "has_skill_md": True,
            "description": self._extract_skill_description(content),
            "enabled": True,
            "status": "created",
        }

    def update_skill(self, name: str, content: str) -> Dict[str, Any]:
        skill_dir = self._validate_skill_dir(name)
        if not skill_dir.is_dir():
            raise HermesAdapterError("Skill not found")
        (skill_dir / "SKILL.md").write_text(content, encoding="utf-8")
        return {
            "name": name,
            "has_skill_md": True,
            "description": self._extract_skill_description(content),
            "enabled": not (skill_dir / ".disabled").exists(),
            "status": "updated",
        }

    def toggle_skill(self, name: str) -> Dict[str, Any]:
        skill_dir = self._validate_skill_dir(name)
        if not skill_dir.is_dir():
            raise HermesAdapterError("Skill not found")
        disabled_marker = skill_dir / ".disabled"
        if disabled_marker.exists():
            disabled_marker.unlink()
            enabled = True
        else:
            disabled_marker.write_text("disabled\n", encoding="utf-8")
            enabled = False
        return {"name": name, "enabled": enabled, "status": "toggled"}

    def delete_skill(self, name: str) -> Dict[str, Any]:
        skill_dir = self._validate_skill_dir(name)
        if not skill_dir.is_dir():
            raise HermesAdapterError("Skill not found")
        shutil.rmtree(skill_dir)
        return {"name": name, "status": "deleted"}

    def sync_config_model(self, model: str) -> bool:
        config_path = self.data_dir / "config.yaml"
        if not config_path.is_file():
            return False
        raw = config_path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise HermesAdapterError("Invalid config.yaml structure")
        if isinstance(data.get("model"), dict):
            data["model"]["default"] = model
        else:
            data["model"] = model
        config_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        return True
