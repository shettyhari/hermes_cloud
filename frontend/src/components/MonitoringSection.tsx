"use client";

import React, { useEffect, useState } from "react";
import { Activity, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface MetricsData {
  cpu_percent: number;
  ram_used_gb: number;
  ram_total_gb: number;
  ram_percent: number;
  disk_used_gb: number;
  disk_total_gb: number;
  disk_percent: number;
  uptime_seconds: number;
  database: { status: string; latency_ms: number | null };
  hermes: { status: string; latency_ms?: number };
  backend: { status: string };
}

export function MonitoringSection() {
  const [metrics, setMetrics] = useState<MetricsData | null>(null);
  const [logs, setLogs] = useState<Array<{ id: string; event_type: string; severity: string; message: string; created_at: string }>>([]);

  const load = async () => {
    const [m, l] = await Promise.all([
      apiFetch<MetricsData>("/api/monitoring/metrics"),
      apiFetch<Array<{ id: string; event_type: string; severity: string; message: string; created_at: string }>>("/api/monitoring/logs?limit=50"),
    ]);
    setMetrics(m);
    setLogs(l);
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 10000);
    return () => clearInterval(id);
  }, []);

  if (!metrics) return <div className="p-6 text-sm text-muted">Loading server metrics...</div>;

  return (
    <div className="space-y-6 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Infrastructure.</h1>
          <p className="text-xs text-muted">Live Lightsail host utilization, database latency, and service health</p>
        </div>
        <button onClick={load} className="rounded-md border border-border bg-card p-2 hover:bg-background">
          <RefreshCw className="h-4 w-4" />
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="text-xs text-muted">Wilson Runtime</div>
          <div className="mt-1 text-base font-semibold capitalize">{metrics.hermes.status}</div>
          <div className="text-xs text-muted">{metrics.hermes.latency_ms ?? "-"} ms</div>
        </div>
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="text-xs text-muted">PostgreSQL (wilson_cloud)</div>
          <div className="mt-1 text-base font-semibold capitalize">{metrics.database.status}</div>
          <div className="text-xs text-muted">{metrics.database.latency_ms ?? "-"} ms</div>
        </div>
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="text-xs text-muted">FastAPI Backend</div>
          <div className="mt-1 text-base font-semibold capitalize">{metrics.backend.status}</div>
          <div className="text-xs text-muted">Uptime: {Math.floor(metrics.uptime_seconds / 3600)}h</div>
        </div>
      </div>

      <div className="rounded-lg border border-border bg-card p-4 space-y-3">
        <h2 className="text-sm font-medium flex items-center gap-2">
          <Activity className="h-4 w-4 text-[#d4af37]" /> System Event & Error Logs
        </h2>
        <div className="space-y-2 max-h-96 overflow-y-auto">
          {logs.map((l) => (
            <div key={l.id} className="rounded-md border border-border bg-background p-2.5 text-xs">
              <div className="flex justify-between text-[11px] text-muted">
                <span className="font-mono">
                  [{l.severity.toUpperCase()}] {l.event_type}
                </span>
                <span>{new Date(l.created_at).toLocaleString()}</span>
              </div>
              <div className="mt-1">{l.message}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
