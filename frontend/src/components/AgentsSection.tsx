"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Bot, Download, KeyRound, Loader2, Pencil, Plus, RefreshCw, RotateCcw, Trash2, X } from "lucide-react";
import { apiFetch, HermesAgent, ProviderInfo } from "@/lib/api";

interface Draft {
  display_name: string;
  description: string;
  provider: string;
  model: string;
  system_prompt: string;
}

const EMPTY_DRAFT: Draft = { display_name: "", description: "", provider: "", model: "", system_prompt: "" };

const inputCls =
  "w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-[#d4af37]/60 disabled:opacity-60";

function StatusBadge({ status }: { status: HermesAgent["status"] }) {
  const map = {
    ready: "border-emerald-500/25 bg-emerald-500/15 text-emerald-400",
    provisioning: "border-[#d4af37]/30 bg-[#d4af37]/10 text-[#d4af37]",
    error: "border-red-500/25 bg-red-500/15 text-red-400",
  } as const;
  const label = { ready: "Ready", provisioning: "Setting up…", error: "Error" }[status];
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${map[status]}`}>
      {status === "provisioning" && <Loader2 className="h-3 w-3 animate-spin" />}
      {label}
    </span>
  );
}

export function AgentsSection({ onOpenKeys }: { onOpenKeys?: () => void }) {
  const [agents, setAgents] = useState<HermesAgent[] | null>(null);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [msg, setMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const [editing, setEditing] = useState<HermesAgent | "new" | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [loadingLive, setLoadingLive] = useState(false);
  const [saving, setSaving] = useState(false);
  const [models, setModels] = useState<string[]>([]);
  const [modelsNote, setModelsNote] = useState<string | null>(null);
  const [envKeys, setEnvKeys] = useState<string[]>([]);

  const load = useCallback(async () => {
    try {
      const [a, p] = await Promise.all([
        apiFetch<HermesAgent[]>("/api/agents"),
        apiFetch<ProviderInfo[]>("/api/providers"),
      ]);
      setAgents(a);
      setProviders(p);
    } catch (e) {
      setMsg({ kind: "err", text: e instanceof Error ? e.message : "Failed to load agents" });
      setAgents([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Keep polling while an agent is being set up on the server.
  const anyProvisioning = agents?.some((a) => a.status === "provisioning");
  useEffect(() => {
    if (!anyProvisioning) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [anyProvisioning, load]);

  const providerById = useMemo(() => Object.fromEntries(providers.map((p) => [p.id, p])), [providers]);
  const selectedProvider = draft.provider ? providerById[draft.provider] : undefined;

  const loadModels = useCallback(
    async (providerId: string) => {
      setModels(providerById[providerId]?.suggested_models || []);
      setModelsNote(null);
      if (!providerId) return;
      try {
        const res = await apiFetch<{ models: string[]; source: string; warning?: string }>(
          `/api/providers/${providerId}/models`,
        );
        setModels(res.models);
        setModelsNote(
          res.warning
            ? `Using suggestions: ${res.warning}`
            : res.source === "live"
              ? `${res.models.length} models available with your key`
              : "Suggestions shown. Add an API key to load the full list.",
        );
      } catch (e) {
        setModelsNote(e instanceof Error ? e.message : "Could not load models");
      }
    },
    [providerById],
  );

  const openNew = () => {
    const first = providers.find((p) => p.has_key) || providers[0];
    setDraft({ ...EMPTY_DRAFT, provider: first?.id || "", model: first?.suggested_models[0] || "" });
    setEnvKeys([]);
    setEditing("new");
    if (first) loadModels(first.id);
  };

  const openEdit = async (agent: HermesAgent) => {
    setEditing(agent);
    setDraft({
      display_name: agent.display_name,
      description: agent.description || "",
      provider: agent.provider || "",
      model: agent.model || "",
      system_prompt: agent.system_prompt || "",
    });
    setEnvKeys([]);
    if (agent.provider) loadModels(agent.provider);
    if (agent.status !== "ready") return;
    // Show what Hermes is actually running right now.
    setLoadingLive(true);
    try {
      const live = await apiFetch<HermesAgent>(`/api/agents/${agent.id}/sync`, { method: "POST" });
      setDraft((d) => ({
        ...d,
        provider: live.provider || d.provider,
        model: live.model || d.model,
        system_prompt: live.system_prompt ?? d.system_prompt,
      }));
      setEnvKeys(live.hermes_env_keys || []);
      if (live.provider && live.provider !== agent.provider) loadModels(live.provider);
    } catch (e) {
      setMsg({ kind: "err", text: `Could not read live settings from Hermes: ${e instanceof Error ? e.message : e}` });
    } finally {
      setLoadingLive(false);
    }
  };

  const close = () => {
    setEditing(null);
    setDraft(EMPTY_DRAFT);
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setSaving(true);
    setMsg(null);
    const body = {
      display_name: draft.display_name.trim(),
      description: draft.description.trim() || null,
      provider: draft.provider || null,
      model: draft.model.trim() || null,
      system_prompt: draft.system_prompt,
    };
    try {
      if (editing === "new") {
        await apiFetch<HermesAgent>("/api/agents", { method: "POST", body: JSON.stringify(body) });
        setMsg({ kind: "ok", text: `Creating "${body.display_name}" in Hermes. This takes about a minute.` });
      } else {
        const changed: Record<string, unknown> = {};
        (Object.keys(body) as (keyof typeof body)[]).forEach((k) => {
          const before = k === "system_prompt" ? editing.system_prompt ?? "" : (editing[k] ?? null);
          if (body[k] !== before) changed[k] = body[k];
        });
        // The editor may show live Hermes values that differ from the stored ones: always send them.
        changed.provider = body.provider;
        changed.model = body.model;
        await apiFetch<HermesAgent>(`/api/agents/${editing.id}`, { method: "PATCH", body: JSON.stringify(changed) });
        setMsg({ kind: "ok", text: `Saved and applied "${body.display_name}" to Hermes.` });
      }
      close();
      await load();
    } catch (err) {
      setMsg({ kind: "err", text: err instanceof Error ? err.message : "Save failed" });
    } finally {
      setSaving(false);
    }
  };

  const remove = async (agent: HermesAgent) => {
    if (
      !window.confirm(
        `Delete "${agent.display_name}"?\n\nThis permanently removes its Hermes profile (memory, skills, sessions) and its conversations here. This cannot be undone.`,
      )
    )
      return;
    try {
      await apiFetch(`/api/agents/${agent.id}`, { method: "DELETE" });
      setMsg({ kind: "ok", text: `Deleted "${agent.display_name}".` });
      await load();
    } catch (e) {
      setMsg({ kind: "err", text: e instanceof Error ? e.message : "Delete failed" });
    }
  };

  const retry = async (agent: HermesAgent) => {
    try {
      await apiFetch(`/api/agents/${agent.id}/retry`, { method: "POST" });
      await load();
    } catch (e) {
      setMsg({ kind: "err", text: e instanceof Error ? e.message : "Retry failed" });
    }
  };

  const providerOptions = useMemo(() => {
    const opts = providers.map((p) => ({ id: p.id, label: `${p.label}${p.has_key ? "" : " (no key yet)"}` }));
    if (draft.provider && !providerById[draft.provider]) {
      opts.unshift({ id: draft.provider, label: `${draft.provider} (configured in Hermes)` });
    }
    return opts;
  }, [providers, providerById, draft.provider]);

  if (!agents) return <div className="p-6 text-sm text-muted">Loading agents...</div>;

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6 md:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Agents.</h1>
          <p className="mt-1 text-xs text-muted">
            Each agent runs in Hermes with its own model, API key, instructions, memory and skills.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={load}
            className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3.5 py-1.5 text-xs text-muted hover:border-[#d4af37]/40 hover:text-foreground"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button
            onClick={openNew}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-1.5 text-xs font-semibold text-black hover:bg-[#e2be4b]"
          >
            <Plus className="h-3.5 w-3.5" /> New agent
          </button>
        </div>
      </div>

      {msg && (
        <div
          className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-2.5 text-xs ${
            msg.kind === "ok" ? "border-[#d4af37]/30 bg-[#d4af37]/10" : "border-red-500/40 bg-red-500/10 text-red-400"
          }`}
        >
          <span>{msg.text}</span>
          <button onClick={() => setMsg(null)} aria-label="Dismiss">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {providers.length > 0 && !providers.some((p) => p.has_key) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3 text-xs">
          <span className="flex items-center gap-2 text-muted">
            <KeyRound className="h-4 w-4 text-[#d4af37]" /> Add a model provider API key first, so new agents can answer.
          </span>
          {onOpenKeys && (
            <button onClick={onOpenKeys} className="rounded-full border border-border px-3 py-1 hover:border-[#d4af37]/40">
              Open API Keys
            </button>
          )}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {agents.map((a) => (
          <div key={a.id} className="flex flex-col gap-3 rounded-xl border border-border bg-card p-5">
            <div className="flex items-start justify-between gap-3">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[#d4af37]/30 bg-[#17140e] text-[#d4af37]">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="truncate text-sm font-semibold">{a.display_name}</div>
                  <div className="truncate font-mono text-[10px] text-muted">
                    profile: {a.profile_name}
                    {a.is_default && " · default"}
                  </div>
                </div>
              </div>
              <StatusBadge status={a.status} />
            </div>

            {a.description && <p className="text-xs text-muted">{a.description}</p>}

            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
              <dt className="text-muted">Provider</dt>
              <dd className="truncate">{a.provider_label || a.provider || <span className="text-muted">Hermes default</span>}</dd>
              <dt className="text-muted">Model</dt>
              <dd className="truncate font-mono text-[11px]">{a.model || <span className="text-muted">Hermes default</span>}</dd>
              {a.owner_email && (
                <>
                  <dt className="text-muted">Owner</dt>
                  <dd className="truncate">{a.owner_email}</dd>
                </>
              )}
            </dl>

            {a.last_error && (
              <div className="flex gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-[11px] text-red-400">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span className="break-words">{a.last_error}</span>
              </div>
            )}

            <div className="mt-auto flex flex-wrap gap-2 pt-1">
              <button
                disabled={a.status === "provisioning"}
                onClick={() => openEdit(a)}
                className="inline-flex items-center gap-1.5 rounded-full border border-border px-3 py-1.5 text-xs hover:border-[#d4af37]/40 disabled:opacity-40"
              >
                <Pencil className="h-3.5 w-3.5" /> Edit
              </button>
              {a.status === "error" && !a.is_default && (
                <button
                  onClick={() => retry(a)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border px-3 py-1.5 text-xs hover:border-[#d4af37]/40"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Retry setup
                </button>
              )}
              {!a.is_default && (
                <button
                  disabled={a.status === "provisioning"}
                  onClick={() => remove(a)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border px-3 py-1.5 text-xs text-red-400 hover:border-red-500/40 disabled:opacity-40"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-4 md:p-10">
          <form onSubmit={save} className="w-full max-w-2xl space-y-4 rounded-2xl border border-border bg-card p-6 shadow-2xl">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold">
                {editing === "new" ? "New agent" : `Edit ${editing.display_name}`}
              </h2>
              <button type="button" onClick={close} className="rounded-md p-1 text-muted hover:text-foreground" aria-label="Close">
                <X className="h-4 w-4" />
              </button>
            </div>

            {loadingLive && (
              <div className="flex items-center gap-2 text-xs text-muted">
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> Reading live settings from Hermes…
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-muted">Name</label>
                <input
                  required
                  maxLength={100}
                  value={draft.display_name}
                  onChange={(e) => setDraft({ ...draft, display_name: e.target.value })}
                  placeholder="Sales Assistant"
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-muted">Description</label>
                <input
                  maxLength={500}
                  value={draft.description}
                  onChange={(e) => setDraft({ ...draft, description: e.target.value })}
                  placeholder="What this agent is for"
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-muted">Model provider</label>
                <select
                  value={draft.provider}
                  disabled={loadingLive}
                  onChange={(e) => {
                    const id = e.target.value;
                    setDraft({ ...draft, provider: id, model: providerById[id]?.suggested_models[0] || "" });
                    loadModels(id);
                  }}
                  className={inputCls}
                >
                  <option value="">Hermes default</option>
                  {providerOptions.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
                {selectedProvider && !selectedProvider.has_key && (
                  <p className="text-[11px] text-red-400">
                    No {selectedProvider.label} key saved.{" "}
                    {onOpenKeys && (
                      <button type="button" onClick={onOpenKeys} className="underline">
                        Add it in API Keys
                      </button>
                    )}
                  </p>
                )}
              </div>
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-medium text-muted">Model</label>
                  {draft.provider && (
                    <button
                      type="button"
                      onClick={() => loadModels(draft.provider)}
                      className="inline-flex items-center gap-1 text-[11px] text-muted hover:text-foreground"
                    >
                      <Download className="h-3 w-3" /> Load models
                    </button>
                  )}
                </div>
                <input
                  list="agent-model-options"
                  value={draft.model}
                  disabled={loadingLive}
                  onChange={(e) => setDraft({ ...draft, model: e.target.value })}
                  placeholder="e.g. gpt-4o-mini"
                  className={`${inputCls} font-mono`}
                />
                <datalist id="agent-model-options">
                  {models.map((m) => (
                    <option key={m} value={m} />
                  ))}
                </datalist>
                {modelsNote && <p className="text-[11px] text-muted">{modelsNote}</p>}
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted">Instructions (system prompt, saved as SOUL.md in Hermes)</label>
              <textarea
                rows={8}
                maxLength={20000}
                value={draft.system_prompt}
                disabled={loadingLive}
                onChange={(e) => setDraft({ ...draft, system_prompt: e.target.value })}
                placeholder="You are a helpful assistant for…"
                className={`${inputCls} font-mono text-xs leading-relaxed`}
              />
            </div>

            {envKeys.length > 0 && (
              <p className="text-[11px] text-muted">
                Keys present in this Hermes profile: <span className="font-mono">{envKeys.join(", ")}</span>
              </p>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={close} className="rounded-full border border-border px-4 py-2 text-xs hover:border-[#d4af37]/40">
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving || loadingLive}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-5 py-2 text-xs font-semibold text-black hover:bg-[#e2be4b] disabled:opacity-50"
              >
                {saving && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {editing === "new" ? "Create agent" : "Save & apply to Hermes"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
