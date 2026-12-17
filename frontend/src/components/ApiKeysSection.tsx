"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Loader2, ShieldCheck, Trash2, X, XCircle } from "lucide-react";
import { apiFetch, ProviderCredentialInfo, ProviderInfo } from "@/lib/api";

export function ApiKeysSection() {
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [creds, setCreds] = useState<Record<string, ProviderCredentialInfo>>({});
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, { ok: boolean; text: string }>>({});
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    const [p, c] = await Promise.all([
      apiFetch<ProviderInfo[]>("/api/providers"),
      apiFetch<ProviderCredentialInfo[]>("/api/credentials"),
    ]);
    setProviders(p);
    setCreds(Object.fromEntries(c.map((x) => [x.provider, x])));
    setLoaded(true);
  }, []);

  useEffect(() => {
    load().catch(() => setLoaded(true));
  }, [load]);

  const setResult = (id: string, ok: boolean, text: string) => setResults((r) => ({ ...r, [id]: { ok, text } }));

  const save = async (id: string) => {
    const key = (inputs[id] || "").trim();
    if (!key) return;
    setBusy(id);
    try {
      await apiFetch(`/api/credentials/${id}`, { method: "PUT", body: JSON.stringify({ api_key: key }) });
      setInputs((i) => ({ ...i, [id]: "" }));
      await load();
      // Verify right away so a typo shows up now, not in the middle of a chat.
      const t = await apiFetch<{ ok: boolean; detail: string }>(`/api/credentials/${id}/test`, { method: "POST" });
      setResult(id, t.ok, t.ok ? `Saved. ${t.detail}. Applied to your agents using this provider.` : `Saved, but: ${t.detail}`);
      await load();
    } catch (e) {
      setResult(id, false, e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy(null);
    }
  };

  const test = async (id: string) => {
    setBusy(id);
    try {
      const t = await apiFetch<{ ok: boolean; detail: string }>(`/api/credentials/${id}/test`, { method: "POST" });
      setResult(id, t.ok, t.detail);
      await load();
    } catch (e) {
      setResult(id, false, e instanceof Error ? e.message : "Test failed");
    } finally {
      setBusy(null);
    }
  };

  const remove = async (p: ProviderInfo) => {
    if (!window.confirm(`Delete your ${p.label} API key?\n\nAgents using ${p.label} will stop answering until you add a key again.`)) return;
    setBusy(p.id);
    try {
      await apiFetch(`/api/credentials/${p.id}`, { method: "DELETE" });
      setResult(p.id, true, "Key deleted and removed from your agents.");
      await load();
    } catch (e) {
      setResult(p.id, false, e instanceof Error ? e.message : "Delete failed");
    } finally {
      setBusy(null);
    }
  };

  if (!loaded) return <div className="p-6 text-sm text-muted">Loading API keys...</div>;

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6 md:p-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">API Keys.</h1>
        <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
          <ShieldCheck className="h-3.5 w-3.5 text-[#d4af37]" />
          Your keys are stored encrypted and are only shown as the last 4 characters. Hermes uses them for your agents.
        </p>
      </div>

      <div className="divide-y divide-border rounded-xl border border-border bg-card">
        {providers.map((p) => {
          const cred = creds[p.id];
          const result = results[p.id];
          return (
            <div key={p.id} className="space-y-3 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <KeyRound className="h-4 w-4 text-[#d4af37]" />
                  <div>
                    <div className="text-sm font-semibold">{p.label}</div>
                    <div className="font-mono text-[10px] text-muted">{p.env_var}</div>
                  </div>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  {cred ? (
                    <>
                      <span className="font-mono text-muted">{cred.key_preview}</span>
                      {cred.last_verify_status === "valid" && (
                        <span className="inline-flex items-center gap-1 text-emerald-400">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Works
                        </span>
                      )}
                      {cred.last_verify_status === "invalid" && (
                        <span className="inline-flex items-center gap-1 text-red-400">
                          <XCircle className="h-3.5 w-3.5" /> Rejected
                        </span>
                      )}
                    </>
                  ) : (
                    <span className="text-muted">Not set</span>
                  )}
                </div>
              </div>

              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  type="password"
                  autoComplete="off"
                  value={inputs[p.id] || ""}
                  onChange={(e) => setInputs((i) => ({ ...i, [p.id]: e.target.value }))}
                  placeholder={cred ? `Replace key (${p.key_hint})` : `Paste your ${p.label} key (${p.key_hint})`}
                  className="flex-1 rounded-xl border border-border bg-background px-3.5 py-2 font-mono text-xs outline-none focus:border-[#d4af37]/60"
                />
                <div className="flex gap-2">
                  <button
                    disabled={busy === p.id || !(inputs[p.id] || "").trim()}
                    onClick={() => save(p.id)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-2 text-xs font-semibold text-black hover:bg-[#e2be4b] disabled:opacity-40"
                  >
                    {busy === p.id && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    Save
                  </button>
                  {cred && (
                    <>
                      <button
                        disabled={busy === p.id}
                        onClick={() => test(p.id)}
                        className="rounded-full border border-border px-3 py-2 text-xs hover:border-[#d4af37]/40 disabled:opacity-40"
                      >
                        Test
                      </button>
                      <button
                        disabled={busy === p.id}
                        onClick={() => remove(p)}
                        aria-label={`Delete ${p.label} key`}
                        className="rounded-full border border-border px-3 py-2 text-xs text-red-400 hover:border-red-500/40 disabled:opacity-40"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </>
                  )}
                </div>
              </div>

              {result && (
                <div
                  className={`flex items-start justify-between gap-2 rounded-lg px-3 py-2 text-[11px] ${
                    result.ok ? "bg-emerald-500/10 text-emerald-400" : "bg-red-500/10 text-red-400"
                  }`}
                >
                  <span>{result.text}</span>
                  <button onClick={() => setResults((r) => Object.fromEntries(Object.entries(r).filter(([k]) => k !== p.id)))} aria-label="Dismiss">
                    <X className="h-3 w-3" />
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
