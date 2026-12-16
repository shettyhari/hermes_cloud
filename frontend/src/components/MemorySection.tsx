"use client";

import React, { useEffect, useState } from "react";
import { Brain, FileText, Plus, Save, Search, Trash2, X } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface MemoryFileItem {
  path: string;
  size_bytes: number;
  modified_at: number;
  readable_text: boolean;
}

export function MemorySection() {
  const [files, setFiles] = useState<MemoryFileItem[]>([]);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [content, setContent] = useState<string>("");
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<Array<{ file: string; line: number; snippet: string }>>([]);
  const [creating, setCreating] = useState(false);
  const [newPath, setNewPath] = useState("memories/");
  const [newContent, setNewContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const loadFiles = async (selectAfter?: string | null) => {
    try {
      const res = await apiFetch<{ files: MemoryFileItem[] }>("/api/memory/files");
      setFiles(res.files);
      const target = selectAfter !== undefined ? selectAfter : selectedPath;
      if (target && res.files.some((f) => f.path === target && f.readable_text)) {
        await openFile(target);
      } else if (!target) {
        const firstText = res.files.find((f) => f.readable_text);
        if (firstText) await openFile(firstText.path);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadFiles(null);
  }, []);

  const openFile = async (path: string) => {
    setSelectedPath(path);
    setCreating(false);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ content: string }>(`/api/memory/file?path=${encodeURIComponent(path)}`);
      setContent(res.content);
    } catch (e) {
      setContent(e instanceof Error ? e.message : "Unable to read file");
    }
  };

  const handleSave = async () => {
    if (!selectedPath) return;
    setSaving(true);
    setStatusMsg(null);
    try {
      await apiFetch("/api/memory/file", {
        method: "PUT",
        body: JSON.stringify({ path: selectedPath, content }),
      });
      setStatusMsg({ type: "ok", text: `Saved ${selectedPath}` });
      await loadFiles(selectedPath);
    } catch (e) {
      setStatusMsg({ type: "err", text: e instanceof Error ? e.message : "Failed to save file" });
    } finally {
      setSaving(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newPath.trim();
    if (!trimmed) return;
    setSaving(true);
    setStatusMsg(null);
    try {
      await apiFetch("/api/memory/file", {
        method: "PUT",
        body: JSON.stringify({ path: trimmed, content: newContent }),
      });
      setCreating(false);
      setNewPath("memories/");
      setNewContent("");
      setStatusMsg({ type: "ok", text: `Created ${trimmed}` });
      await loadFiles(trimmed);
    } catch (e) {
      setStatusMsg({ type: "err", text: e instanceof Error ? e.message : "Failed to create memory file" });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (path: string) => {
    setSaving(true);
    setStatusMsg(null);
    try {
      await apiFetch(`/api/memory/file?path=${encodeURIComponent(path)}`, { method: "DELETE" });
      if (selectedPath === path) {
        setSelectedPath(null);
        setContent("");
      }
      setStatusMsg({ type: "ok", text: `Deleted ${path}` });
      await loadFiles(selectedPath === path ? null : selectedPath);
    } catch (e) {
      setStatusMsg({ type: "err", text: e instanceof Error ? e.message : "Failed to delete memory file" });
    } finally {
      setSaving(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    const res = await apiFetch<{ matches: Array<{ file: string; line: number; snippet: string }> }>(
      `/api/memory/search?q=${encodeURIComponent(query)}`
    );
    setMatches(res.matches);
  };

  return (
    <div className="space-y-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Intelligence.</h1>
          <p className="text-xs text-muted">
            Manage Wilson native persistent memory (MEMORY.md, USER.md, SOUL.md, memories/*.md).
          </p>
        </div>
        <button
          onClick={() => {
            setCreating(true);
            setStatusMsg(null);
          }}
          className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-2 text-xs font-semibold text-black hover:bg-[#e2be4b]"
        >
          <Plus className="h-3.5 w-3.5" /> New Memory File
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

      <form onSubmit={handleSearch} className="flex gap-2">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search across Wilson memory files..."
            className="w-full rounded-md border border-border bg-card py-2 pl-9 pr-3 text-xs outline-none focus:border-[#d4af37]/60"
          />
        </div>
        <button type="submit" className="rounded-full bg-[#d4af37] px-4 py-2 text-xs font-semibold text-black hover:bg-[#e2be4b]">
          Search Memory
        </button>
      </form>

      {matches.length > 0 && (
        <div className="rounded-lg border border-border bg-card p-4 space-y-2">
          <div className="text-xs font-medium">Search Results ({matches.length})</div>
          {matches.map((m, idx) => (
            <div key={idx} className="rounded-md border border-border bg-background p-2 text-xs">
              <span className="font-mono text-[#d4af37]">
                {m.file}:{m.line}
              </span>{" "}
              — {m.snippet}
            </div>
          ))}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-border bg-card p-4 space-y-2">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Brain className="h-4 w-4 text-[#d4af37]" /> Native Memory Files
          </div>
          {files.length === 0 ? (
            <p className="text-xs text-muted">No Wilson memory files found yet.</p>
          ) : (
            files.map((f) => (
              <div
                key={f.path}
                className={`group flex w-full items-center justify-between rounded-md border px-3 py-2 text-left text-xs ${
                  selectedPath === f.path && !creating ? "border-[#d4af37]/50 bg-[#d4af37]/10" : "border-border bg-background"
                }`}
              >
                <button
                  disabled={!f.readable_text}
                  onClick={() => openFile(f.path)}
                  className="flex min-w-0 flex-1 items-center gap-2 font-mono text-left disabled:opacity-50"
                >
                  <FileText className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">{f.path}</span>
                </button>
                <div className="flex shrink-0 items-center gap-2">
                  <span className="text-[10px] text-muted">{(f.size_bytes / 1024).toFixed(1)} KB</span>
                  {f.readable_text && (
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleDelete(f.path)}
                      className="rounded p-1 text-muted opacity-0 group-hover:opacity-100 hover:bg-red-500/10 hover:text-red-400 transition-opacity"
                      title={`Delete ${f.path}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="lg:col-span-2 rounded-lg border border-border bg-card p-4 space-y-3">
          {creating ? (
            <form onSubmit={handleCreate} className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-[#d4af37]">Create New Memory File</span>
                <button
                  type="button"
                  onClick={() => setCreating(false)}
                  className="rounded p-1 text-muted hover:bg-background"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <input
                value={newPath}
                onChange={(e) => setNewPath(e.target.value)}
                placeholder="e.g. memories/preferences.md or USER.md"
                required
                className="w-full rounded-md border border-border bg-background px-3 py-2 font-mono text-xs outline-none focus:border-[#d4af37]/60"
              />
              <textarea
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                rows={14}
                placeholder="# Memory content..."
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
                  disabled={saving}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-1.5 text-xs font-semibold text-black hover:bg-[#e2be4b] disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" /> {saving ? "Creating..." : "Create File"}
                </button>
              </div>
            </form>
          ) : (
            <>
              <div className="flex items-center justify-between gap-2">
                <div className="text-xs font-mono text-muted">{selectedPath || "Select a memory file"}</div>
                {selectedPath && (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => handleDelete(selectedPath)}
                      className="inline-flex items-center gap-1 rounded-full border border-red-500/30 bg-red-500/10 px-3 py-1 text-xs text-red-400 hover:bg-red-500/20 disabled:opacity-50"
                    >
                      <Trash2 className="h-3 w-3" /> Delete
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={handleSave}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-3.5 py-1 text-xs font-semibold text-black hover:bg-[#e2be4b] disabled:opacity-50"
                    >
                      <Save className="h-3 w-3" /> {saving ? "Saving..." : "Save Changes"}
                    </button>
                  </div>
                )}
              </div>
              {selectedPath ? (
                <textarea
                  value={content}
                  onChange={(e) => setContent(e.target.value)}
                  rows={18}
                  className="w-full rounded-md border border-border bg-background p-3 font-mono text-xs outline-none focus:border-[#d4af37]/60"
                />
              ) : (
                <pre className="max-h-[480px] overflow-auto rounded-md bg-background p-3 font-mono text-xs whitespace-pre-wrap text-muted">
                  Select a memory file to view or edit, or create a new .md memory file.
                </pre>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
