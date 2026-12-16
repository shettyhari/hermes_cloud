import time
from typing import Any, Dict

import psutil
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.hermes_adapter import HermesAdapter


async def collect_server_metrics(db: AsyncSession) -> Dict[str, Any]:
    cpu_percent = psutil.cpu_percent(interval=0.1)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    boot_time = psutil.boot_time()
    uptime_seconds = int(time.time() - boot_time)

    db_status = "offline"
    db_latency_ms = None
    try:
        t0 = time.perf_counter()
        await db.execute(text("SELECT 1"))
        db_latency_ms = int((time.perf_counter() - t0) * 1000)
        db_status = "online"
    except Exception:
        db_status = "error"

    hermes = HermesAdapter()
    hermes_health = await hermes.health_check()

    return {
        "server_status": "online",
        "cpu_percent": round(cpu_percent, 1),
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "ram_percent": round(mem.percent, 1),
        "disk_used_gb": round(disk.used / (1024**3), 2),
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "disk_percent": round(disk.percent, 1),
        "uptime_seconds": uptime_seconds,
        "database": {"status": db_status, "latency_ms": db_latency_ms},
        "hermes": hermes_health,
        "backend": {"status": "online"},
    }
