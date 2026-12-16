"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Pencil, Plus, Power, Save, Trash2, Wrench, X, XCircle } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface SkillsResponse {
  skills: Array<{ name: string; has_skill_md: boolean; description: string; enabled: boolean }>;
  runtime_status: string;
  native_tools: Array<{ name: string; description: string; permission: string }>;
}

interface ToolExecution {
  id: string;
  tool_name: string;
  skill_name?: string;
  status: string;
  duration_ms?: number;
  error_message?: string;
  created_at: string;
}

const DEFAULT_SKILL_TEMPLATE = `---
name: custom-skill
description: Describe what this Wilson skill does
---

# Instructions

Provide clear step-by-step instructions for Wilson Agent.
`;

export function SkillsSection() {
  const [data, setData] = useState<SkillsResponse | null>(null);
  const [executions, setExecutions] = useState<ToolExecution[]>([]);
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [newContent, setNewContent] = useState(DEFAULT_SKILL_TEMPLATE);
  const [editingSkill, setEditingSkill] = useState<string | null>(null);
  const [editContent, setEditContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const load = async () => {
    try {
      const [s, ex] = await Promise.all([
        apiFetch<SkillsResponse>("/api/skills"),
        apiFetch<ToolExecution[]>("/api/skills/executions"),
      ]);
      setData(s);
      setExecutions(ex);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newName.trim();
    if (!trimmed) return;
    setBusy(true);
    setStatusMsg(null);
    try {
      await apiFetch("/api/skills", {
        method: "POST",
        body: JSON.stringify({ name: trimmed, content: newContent }),
      });
      setCreating(false);
      setNewName("");
      setNewContent(DEFAULT_SKILL_TEMPLATE);
      setStatusMsg({ type: "ok", text: `Skill '${trimmed}' created.` });
      await load();
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to create skill" });
    } finally {
      setBusy(false);
    }
  };

  const handleOpenEdit = async (name: string) => {
    setBusy(true);
    setStatusMsg(null);
    setCreating(false);
    try {
      const res = await apiFetch<{ name: string; content: string; enabled: boolean }>(`/api/skills/${encodeURIComponent(name)}`);
      setEditingSkill(name);
      setEditContent(res.content);
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to load SKILL.md" });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingSkill) return;
    setBusy(true);
    setStatusMsg(null);
    try {
      await apiFetch(`/api/skills/${encodeURIComponent(editingSkill)}`, {
        method: "PUT",
        body: JSON.stringify({ content: editContent }),
      });
      setStatusMsg({ type: "ok", text: `Updated SKILL.md for '${editingSkill}'.` });
      setEditingSkill(null);
      await load();
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to update skill" });
    } finally {
      setBusy(false);
    }
  };

  const handleToggle = async (name: string) => {
    setBusy(true);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ name: string; enabled: boolean }>(`/api/skills/${encodeURIComponent(name)}/toggle`, {
        method: "PATCH",
      });
      setStatusMsg({ type: "ok", text: `Skill '${name}' ${res.enabled ? "enabled" : "disabled"}.` });
      await load();
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to toggle skill" });
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (name: string) => {
    setBusy(true);
    setStatusMsg(null);
    try {
      await apiFetch(`/api/skills/${encodeURIComponent(name)}`, { method: "DELETE" });
      if (editingSkill === name) setEditingSkill(null);
      setStatusMsg({ type: "ok", text: `Deleted skill '${name}'.` });
      await load();
    } catch (err) {
      setStatusMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to delete skill" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Skills & Tools.</h1>
          <p className="text-xs text-muted">Installed Wilson Agent skills, native tools, and execution history</p>
        </div>
        <button
          onClick={() => {
            setCreating(true);
            setEditingSkill(null);
            setStatusMsg(null);
          }}
          className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-2 text-xs font-semibold text-black hover:bg-[#e2be4b]"
        >
          <Plus className="h-3.5 w-3.5" /> New Skill
        </button>
      </div>

      {statusMsg && (
        <div
          className={`rounded-lg border px-3.5 py-2 text-xs ${
            statusMsg.type === "ok"
              ? "border-[#d4af37]/30 bg-[#d4af37]/10 text-foreground"
              : "border-red-500/40 bg-red-500/10 text-red-400"
          }`}
        >
          {statusMsg.text}
        </div>
      )}

      {creating && (
        <form onSubmit={handleCreate} className="rounded-lg border border-[#d4af37]/30 bg-card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium text-[#d4af37]">Create New Wilson Skill</h2>
            <button type="button" onClick={() => setCreating(false)} className="rounded p-1 text-muted hover:bg-background">
              <X className="h-4 w-4" />
            </button>
          </div>
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Skill folder name (e.g. executive-briefing)"
            required
            className="w-full rounded-md border border-border bg-background px-3 py-2 font-mono text-xs outline-none focus:border-[#d4af37]/60"
          />
          <textarea
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            rows={10}
            required
            className="w-full rounded-md border border-border bg-background p-3 font-mono text-xs outline-none focus:border-[#d4af37]/60"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setCreating(false)}
              className="rounded-full border border-border px-4 py-1.5 text-xs text-muted hover:text-foreground"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-1.5 text-xs font-semibold text-black hover:bg-[#e2be4b] disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" /> {busy ? "Creating..." : "Create Skill"}
            </button>
          </div>
        </form>
      )}

      {editingSkill && (
        <form onSubmit={handleSaveEdit} className="rounded-lg border border-[#d4af37]/30 bg-card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium text-[#d4af37]">
              Editing <span className="font-mono">{editingSkill}/SKILL.md</span>
            </h2>
            <button type="button" onClick={() => setEditingSkill(null)} className="rounded p-1 text-muted hover:bg-background">
              <X className="h-4 w-4" />
            </button>
          </div>
          <textarea
            value={editContent}
            onChange={(e) => setEditContent(e.target.value)}
            rows={12}
            required
            className="w-full rounded-md border border-border bg-background p-3 font-mono text-xs outline-none focus:border-[#d4af37]/60"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setEditingSkill(null)}
              className="rounded-full border border-border px-4 py-1.5 text-xs text-muted hover:text-foreground"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-1.5 text-xs font-semibold text-black hover:bg-[#e2be4b] disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" /> {busy ? "Saving..." : "Save SKILL.md"}
            </button>
          </div>
        </form>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-border bg-card p-4 space-y-3">
          <h2 className="text-sm font-medium">Installed Wilson Skills ({data?.skills.length ?? 0})</h2>
          {!data?.skills.length ? (
            <p className="text-xs text-muted">No custom skills found in Wilson data directory yet.</p>
          ) : (
            <div className="space-y-2">
              {data.skills.map((s) => (
                <div key={s.name} className="rounded-md border border-border bg-background p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold font-mono">{s.name}</span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleToggle(s.name)}
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition-colors ${
                          s.enabled
                            ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-400 hover:bg-emerald-500/25"
                            : "border-border bg-card text-muted hover:text-foreground"
                        }`}
                        title={s.enabled ? "Disable skill" : "Enable skill"}
                      >
                        <Power className="h-2.5 w-2.5" />
                        {s.enabled ? "Enabled" : "Disabled"}
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleOpenEdit(s.name)}
                        className="rounded p-1 text-muted hover:bg-card hover:text-[#d4af37]"
                        title="Edit SKILL.md"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleDelete(s.name)}
                        className="rounded p-1 text-muted hover:bg-red-500/10 hover:text-red-400"
                        title="Delete skill"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <p className="mt-1 text-xs text-muted">{s.description}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-border bg-card p-4 space-y-3">
          <h2 className="text-sm font-medium">Configured Runtime Tools</h2>
          <div className="space-y-2">
            {(data?.native_tools || []).map((t) => (
              <div key={t.name} className="rounded-md border border-border bg-background p-3">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-xs font-semibold font-mono">
                    <Wrench className="h-3.5 w-3.5 text-[#d4af37]" /> {t.name}
                  </span>
                  <span className="text-[10px] text-muted">{t.permission}</span>
                </div>
                <p className="mt-1 text-xs text-muted">{t.description}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-border bg-card p-4 space-y-3">
        <h2 className="text-sm font-medium">Recent Tool Executions</h2>
        {executions.length === 0 ? (
          <p className="text-xs text-muted">No tool executions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-muted">
                <tr>
                  <th className="py-2 pr-4">Tool</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Duration</th>
                  <th className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {executions.map((ex) => (
                  <tr key={ex.id}>
                    <td className="py-2 pr-4 font-mono">{ex.tool_name}</td>
                    <td className="py-2 pr-4">
                      {ex.status === "success" ? (
                        <span className="inline-flex items-center gap-1 text-emerald-400">
                          <CheckCircle2 className="h-3.5 w-3.5" /> success
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-red-400">
                          <XCircle className="h-3.5 w-3.5" /> {ex.status}
                        </span>
                      )}
                    </td>
                    <td className="py-2 pr-4 text-muted">{ex.duration_ms ? `${ex.duration_ms} ms` : "-"}</td>
                    <td className="py-2 text-muted">{new Date(ex.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
