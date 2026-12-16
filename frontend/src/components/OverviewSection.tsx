"use client";

import React, { useEffect, useState } from "react";
import { Activity, AlertTriangle, Bot, Cpu, HardDrive, MessageSquare, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface OverviewData {
  metrics: {
    server_status: string;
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
  };
  counts: {
    total_conversations: number;
    active_conversations: number;
    total_messages: number;
    total_tokens: number;
    total_api_requests: number;
  };
  integrations: Record<string, { status: string; enabled: boolean }>;
  recent_activities: Array<{ id: string; event_type: string; severity: string; message: string; created_at: string }>;
  recent_errors: Array<{ id: string; event_type: string; severity: string; message: string; created_at: string }>;
}

function formatUptime(sec: number): string {
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return `${d}d ${h}h ${m}m`;
}

export function OverviewSection() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      const res = await apiFetch<OverviewData>("/api/monitoring/overview");
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load overview");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, []);

  if (loading) return <div className="p-6 text-sm text-muted">Loading live platform telemetry...</div>;
  if (error || !data) return <div className="p-6 text-sm text-red-400">{error || "No data"}</div>;

  const { metrics, counts, integrations } = data;
  const statusPill = (st: string) =>
    st === "online" || st === "connected"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : "bg-red-500/15 text-red-400 border-red-500/30";

  return (
    <div className="space-y-6 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Command Center.</h1>
          <p className="text-xs text-muted">Real-time Wilson Agent, Lightsail infrastructure, and channel status</p>
        </div>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3.5 py-1.5 text-xs text-muted hover:border-[#d4af37]/40 hover:text-foreground"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {/* Top Status Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Wilson Agent</span>
            <Bot className="h-4 w-4 text-[#d4af37]" />
          </div>
          <div className="mt-2 flex items-center gap-2">
            <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${statusPill(metrics.hermes.status)}`}>
              {metrics.hermes.status}
            </span>
            {metrics.hermes.latency_ms !== undefined && (
              <span className="text-xs text-muted">{metrics.hermes.latency_ms} ms</span>
            )}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4">
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Server & Uptime</span>
            <Activity className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 flex items-center justify-between">
            <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${statusPill(metrics.server_status)}`}>
              {metrics.server_status}
            </span>
            <span className="text-xs font-mono text-muted">{formatUptime(metrics.uptime_seconds)}</span>
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4">
          <div className="flex items-center justify-between text-xs text-muted">
            <span>Conversations / Messages</span>
            <MessageSquare className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 text-lg font-semibold">
            {counts.total_conversations} <span className="text-xs font-normal text-muted">({counts.active_conversations} active)</span>
          </div>
          <div className="text-xs text-muted">{counts.total_messages} total messages</div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4">
          <div className="flex items-center justify-between text-xs text-muted">
            <span>OpenAI API Usage</span>
            <Cpu className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 text-lg font-semibold">{counts.total_tokens.toLocaleString()} tokens</div>
          <div className="text-xs text-muted">{counts.total_api_requests} completed requests</div>
        </div>
      </div>

      {/* Resource Utilization + Channel Connections */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-border bg-card p-4 space-y-4">
          <h2 className="text-sm font-medium flex items-center gap-2">
            <HardDrive className="h-4 w-4 text-[#d4af37]" /> Server Resources
          </h2>
          {[
            { label: "CPU Usage", pct: metrics.cpu_percent, sub: `${metrics.cpu_percent}%` },
            { label: "RAM Usage", pct: metrics.ram_percent, sub: `${metrics.ram_used_gb} / ${metrics.ram_total_gb} GB (${metrics.ram_percent}%)` },
            { label: "Disk Usage", pct: metrics.disk_percent, sub: `${metrics.disk_used_gb} / ${metrics.disk_total_gb} GB (${metrics.disk_percent}%)` },
          ].map((item) => (
            <div key={item.label} className="space-y-1">
              <div className="flex justify-between text-xs">
                <span>{item.label}</span>
                <span className="font-mono text-muted">{item.sub}</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-background">
                <div className="h-full bg-[#d4af37] transition-all" style={{ width: `${Math.min(item.pct, 100)}%` }} />
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-lg border border-border bg-card p-4 space-y-3">
          <h2 className="text-sm font-medium">Channel & Provider Connections</h2>
          <div className="space-y-2.5">
            {[
              { key: "telegram_bot_api", label: "Telegram Bot API" },
              { key: "meta_whatsapp_cloud", label: "WhatsApp Business Cloud API" },
              { key: "openai", label: "OpenAI Model Provider" },
            ].map((ch) => {
              const info = integrations[ch.key] || { status: "disconnected", enabled: false };
              return (
                <div key={ch.key} className="flex items-center justify-between rounded-md border border-border bg-background px-3 py-2">
                  <span className="text-xs font-medium">{ch.label}</span>
                  <span className={`rounded-full border px-2 py-0.5 text-[11px] ${statusPill(info.status)}`}>
                    {info.status}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Recent Activities & Errors */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-border bg-card p-4">
          <h2 className="mb-3 text-sm font-medium">Recent Agent Activities</h2>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {data.recent_activities.length === 0 ? (
              <p className="text-xs text-muted">No recorded activity yet.</p>
            ) : (
              data.recent_activities.map((a) => (
                <div key={a.id} className="rounded-md border border-border bg-background p-2.5 text-xs">
                  <div className="flex justify-between text-[11px] text-muted">
                    <span className="font-mono">{a.event_type}</span>
                    <span>{new Date(a.created_at).toLocaleString()}</span>
                  </div>
                  <div className="mt-1">{a.message}</div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-4">
          <h2 className="mb-3 text-sm font-medium flex items-center gap-1.5">
            <AlertTriangle className="h-4 w-4 text-red-400" /> Recent Errors
          </h2>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {data.recent_errors.length === 0 ? (
              <p className="text-xs text-muted">No recent errors.</p>
            ) : (
              data.recent_errors.map((e) => (
                <div key={e.id} className="rounded-md border border-red-500/30 bg-red-500/5 p-2.5 text-xs">
                  <div className="flex justify-between text-[11px] text-red-400">
                    <span className="font-mono">{e.event_type}</span>
                    <span>{new Date(e.created_at).toLocaleString()}</span>
                  </div>
                  <div className="mt-1">{e.message}</div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
