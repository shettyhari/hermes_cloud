"use client";

import React, { useEffect, useState } from "react";
import { Play, RefreshCw, RotateCcw, Square, Terminal } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AgentStatusResponse {
  agent: {
    id: string;
    name: string;
    runtime_type: string;
    runtime_version: string;
    status: string;
    active_model: string;
    endpoint_url: string;
  };
  health: { status: string; latency_ms?: number; detail?: string };
  available_models: string[];
  skills_count: number;
  active_sessions: Array<{ id: string; session_key: string; last_activity_at: string }>;
}

const DEFAULT_MODELS = [
  "gpt-4o",
  "gpt-4o-mini",
  "gpt-4.1",
  "o3-mini",
  "gpt-5",
  "anthropic/claude-sonnet-4",
  "anthropic/claude-3.7-sonnet",
  "google/gemini-2.5-pro",
  "google/gemini-2.5-flash",
  "nousresearch/hermes-3-llama-3.1-70b",
  "deepseek/deepseek-r1",
];

export function AgentSection() {
  const [data, setData] = useState<AgentStatusResponse | null>(null);
  const [logs, setLogs] = useState<string>("");
  const [modelInput, setModelInput] = useState("gpt-4o");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    const res = await apiFetch<AgentStatusResponse>("/api/agent/status");
    setData(res);
    setModelInput(res.agent.active_model);
    try {
      const logRes = await apiFetch<{ logs: string }>("/api/agent/logs?tail=120");
      setLogs(logRes.logs);
    } catch {
      // Non-admin users won't see container logs
    }
  };

  useEffect(() => {
    load();
  }, []);

  const control = async (action: "start" | "stop" | "restart") => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await apiFetch<{ status: string }>(`/api/agent/control/${action}`, { method: "POST" });
      setMsg(`Action '${action}' executed (container status: ${res.status})`);
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };

  const saveModel = async (newModel: string) => {
    setModelInput(newModel);
    setBusy(true);
    setMsg(null);
    try {
      await apiFetch("/api/agent/settings", {
        method: "PUT",
        body: JSON.stringify({ active_model: newModel }),
      });
      setMsg(`Model preference updated to ${newModel}.`);
      await load();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Failed to update model");
    } finally {
      setBusy(false);
    }
  };

  if (!data) return <div className="p-6 text-sm text-muted">Loading Wilson Agent status...</div>;

  const isOnline = data.agent.status === "online";
  const modelChoices = Array.from(new Set([...DEFAULT_MODELS, ...(data.available_models || []), modelInput]));

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6 md:p-8">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold tracking-tight">Agent Control.</h1>
        <button
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3.5 py-1.5 text-xs text-muted hover:border-[#d4af37]/40 hover:text-foreground"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {msg && (
        <div className="rounded-xl border border-[#d4af37]/30 bg-[#d4af37]/10 px-4 py-2.5 text-xs text-foreground">
          {msg}
        </div>
      )}

      {/* Runtime Status Card */}
      <div className="rounded-xl border border-border bg-card p-6 space-y-5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-muted">Runtime Status</span>
          <span
            className={`rounded-full px-3 py-0.5 text-[11px] font-medium ${
              isOnline
                ? "border border-emerald-500/25 bg-emerald-500/15 text-emerald-400"
                : "border border-red-500/25 bg-red-500/15 text-red-400"
            }`}
          >
            {isOnline ? "Active" : data.agent.status}
          </span>
        </div>

        <div>
          <div className="text-2xl font-semibold tracking-tight">
            {isOnline ? "Operational" : "Offline"}
          </div>
          <div className="mt-1 text-xs text-muted">
            Wilson Agent • Official runtime ({data.agent.runtime_version}) • {data.active_sessions.length} active sessions
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <button
            disabled={busy}
            onClick={() => control("start")}
            className="inline-flex items-center justify-center gap-2 rounded-full border border-border bg-background/70 px-5 py-2.5 text-xs font-medium hover:border-[#d4af37]/40 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5 text-emerald-400" /> Start
          </button>
          <button
            disabled={busy}
            onClick={() => control("stop")}
            className="inline-flex items-center justify-center gap-2 rounded-full border border-border bg-background/70 px-5 py-2.5 text-xs font-medium hover:border-red-500/40 disabled:opacity-50"
          >
            <Square className="h-3.5 w-3.5 text-red-400" /> Stop
          </button>
        </div>

        <button
          disabled={busy}
          onClick={() => control("restart")}
          className="flex w-full items-center justify-center gap-2 rounded-full border border-border bg-background/70 px-5 py-2.5 text-xs font-medium hover:border-[#d4af37]/40 disabled:opacity-50"
        >
          <RotateCcw className="h-3.5 w-3.5 text-[#d4af37]" /> Restart Wilson Runtime
        </button>
      </div>

      {/* Model Preference Card */}
      <div className="rounded-xl border border-border bg-card p-6 space-y-3">
        <label className="block text-xs font-medium text-muted">Model Preference</label>
        <select
          value={modelInput}
          disabled={busy}
          onChange={(e) => saveModel(e.target.value)}
          className="w-full rounded-xl border border-border bg-background px-4 py-3 text-sm font-medium outline-none focus:border-[#d4af37]/60"
        >
          {modelChoices.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <p className="text-[11px] text-muted">
          Persisted in PostgreSQL <span className="font-mono">wilson_cloud</span> and applied to new Wilson Agent turns.
        </p>
      </div>

      {/* Runtime Container Logs */}
      <div className="rounded-xl border border-border bg-card p-6 space-y-3">
        <div className="flex items-center gap-2 text-xs font-medium text-muted">
          <Terminal className="h-4 w-4 text-[#d4af37]" /> Wilson Container Logs
        </div>
        <pre className="max-h-72 overflow-auto rounded-xl border border-border bg-black/80 p-4 font-mono text-[11px] text-emerald-300/90">
          {logs || "Container logs available when running on Docker/Lightsail."}
        </pre>
      </div>
    </div>
  );
}
