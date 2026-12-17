"use client";

import React, { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy, Pencil, Plus, Search, Send, Square, Trash2, Wrench, X } from "lucide-react";
import { apiFetch, Conversation, HermesAgent, Message } from "@/lib/api";

export function ChatSection() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [search, setSearch] = useState("");
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamText, setStreamText] = useState("");
  const [activeTool, setActiveTool] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [agents, setAgents] = useState<HermesAgent[]>([]);
  const [newChatAgentId, setNewChatAgentId] = useState<string>("");
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = async (q?: string) => {
    const query = q ? `?q=${encodeURIComponent(q)}` : "";
    const list = await apiFetch<Conversation[]>(`/api/chat/conversations${query}`);
    setConversations(list);
    if (!activeId && list.length > 0) {
      setActiveId(list[0].id);
    }
  };

  const loadMessages = async (convId: string) => {
    const msgs = await apiFetch<Message[]>(`/api/chat/conversations/${convId}/messages`);
    setMessages(msgs);
  };

  useEffect(() => {
    loadConversations();
    apiFetch<HermesAgent[]>("/api/agents")
      .then((list) => {
        const ready = list.filter((a) => a.status === "ready");
        setAgents(ready);
        const def = ready.find((a) => a.is_default) || ready[0];
        if (def) setNewChatAgentId(def.id);
      })
      .catch(() => setAgents([]));
  }, []);

  const activeConversation = conversations.find((c) => c.id === activeId);
  const currentAgentName =
    activeConversation?.agent_name || agents.find((a) => a.id === newChatAgentId)?.display_name || "Wilson";

  useEffect(() => {
    if (activeId) {
      loadMessages(activeId);
    } else {
      setMessages([]);
    }
  }, [activeId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamText]);

  const handleNewChat = async () => {
    const conv = await apiFetch<Conversation>("/api/chat/conversations", {
      method: "POST",
      body: JSON.stringify({ title: "New Conversation", agent_id: newChatAgentId || undefined }),
    });
    setConversations((prev) => [conv, ...prev]);
    setActiveId(conv.id);
    setMessages([]);
  };

  const handleStartRename = (e: React.MouseEvent, c: Conversation) => {
    e.stopPropagation();
    setEditingId(c.id);
    setEditTitle(c.title);
  };

  const handleSaveRename = async (e: React.FormEvent | React.MouseEvent, id: string) => {
    e.stopPropagation();
    if ("preventDefault" in e) e.preventDefault();
    const trimmed = editTitle.trim();
    if (!trimmed) return;
    try {
      const updated = await apiFetch<Conversation>(`/api/chat/conversations/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ title: trimmed }),
      });
      setConversations((prev) => prev.map((c) => (c.id === id ? { ...c, title: updated.title || trimmed } : c)));
      setEditingId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rename conversation");
    }
  };

  const handleDeleteConversation = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    try {
      await apiFetch(`/api/chat/conversations/${id}`, { method: "DELETE" });
      setConversations((prev) => {
        const next = prev.filter((c) => c.id !== id);
        if (activeId === id) {
          setActiveId(next.length > 0 ? next[0].id : null);
        }
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete conversation");
    }
  };

  const handleStop = () => {
    abortRef.current?.abort();
    setStreaming(false);
    setActiveTool(null);
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || streaming) return;

    const prompt = input.trim();
    setInput("");
    setError(null);
    setStreaming(true);
    setStreamText("");
    setActiveTool(null);

    const optimisticUser: Message = {
      id: `tmp-${Date.now()}`,
      conversation_id: activeId || "",
      sender_type: "user",
      content: prompt,
      attachments: [],
      delivery_status: "delivered",
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const token = localStorage.getItem("hermes_token");
      const res = await fetch("/api/chat/stream", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        credentials: "include",
        signal: controller.signal,
        body: JSON.stringify({
          content: prompt,
          conversation_id: activeId,
          agent_id: activeId ? undefined : newChatAgentId || undefined,
        }),
      });

      if (!res.ok || !res.body) {
        throw new Error(`Stream error (${res.status})`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let resolvedConvId = activeId;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data:")) continue;
          const raw = line.slice(5).trim();
          if (!raw) continue;
          const evt = JSON.parse(raw);
          if (evt.type === "session") {
            resolvedConvId = evt.conversation_id;
            if (!activeId) setActiveId(evt.conversation_id);
          } else if (evt.type === "tool_call") {
            setActiveTool(evt.tool_name);
          } else if (evt.type === "token") {
            setActiveTool(null);
            setStreamText((prev) => prev + evt.content);
          } else if (evt.type === "error") {
            setError(evt.message);
          }
        }
      }

      if (resolvedConvId) {
        await loadMessages(resolvedConvId);
      }
      await loadConversations(search);
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError(err instanceof Error ? err.message : "Failed to communicate with Wilson");
      }
    } finally {
      setStreaming(false);
      setStreamText("");
      setActiveTool(null);
    }
  };

  const copyText = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <div className="flex h-[calc(100vh-3rem)] md:h-screen overflow-hidden">
      {/* Conversation List */}
      <div className="hidden w-72 shrink-0 flex-col border-r border-border bg-card lg:flex">
        <div className="p-3 space-y-2 border-b border-border">
          <button
            onClick={handleNewChat}
            className="flex w-full items-center justify-center gap-1.5 rounded-full bg-[#d4af37] px-3 py-2 text-xs font-semibold text-black hover:bg-[#e2be4b]"
          >
            <Plus className="h-3.5 w-3.5" /> New Chat
          </button>
          {agents.length > 1 && (
            <select
              value={newChatAgentId}
              onChange={(e) => setNewChatAgentId(e.target.value)}
              title="Agent for new chats"
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-xs outline-none focus:border-[#d4af37]/60"
            >
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  New chats with: {a.display_name}
                </option>
              ))}
            </select>
          )}
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                loadConversations(e.target.value);
              }}
              placeholder="Search conversations..."
              className="w-full rounded-md border border-border bg-background py-1.5 pl-8 pr-3 text-xs outline-none focus:border-indigo-500"
            />
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.map((c) => (
            <div
              key={c.id}
              onClick={() => editingId !== c.id && setActiveId(c.id)}
              className={`group flex items-center justify-between gap-2 rounded-md px-3 py-2 text-left text-xs transition-colors cursor-pointer ${
                activeId === c.id
                  ? "bg-[#d4af37]/15 text-[#d4af37] border border-[#d4af37]/25"
                  : "hover:bg-background text-foreground border border-transparent"
              }`}
            >
              {editingId === c.id ? (
                <form onSubmit={(e) => handleSaveRename(e, c.id)} className="flex flex-1 items-center gap-1" onClick={(e) => e.stopPropagation()}>
                  <input
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    autoFocus
                    className="w-full rounded border border-[#d4af37]/40 bg-background px-2 py-1 text-xs text-foreground outline-none"
                  />
                  <button
                    type="submit"
                    className="rounded p-1 text-emerald-400 hover:bg-emerald-500/10"
                    title="Save title"
                  >
                    <Check className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setEditingId(null);
                    }}
                    className="rounded p-1 text-muted hover:bg-background"
                    title="Cancel"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </form>
              ) : (
                <>
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium">{c.title}</div>
                    <div className="mt-0.5 truncate text-[10px] text-muted">
                      {c.agent_name ? `${c.agent_name} · ` : ""}
                      {new Date(c.last_message_at).toLocaleDateString()}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                    <button
                      type="button"
                      onClick={(e) => handleStartRename(e, c)}
                      className="rounded p-1 text-muted hover:bg-background hover:text-[#d4af37]"
                      title="Rename conversation"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={(e) => handleDeleteConversation(e, c.id)}
                      className="rounded p-1 text-muted hover:bg-red-500/10 hover:text-red-400"
                      title="Delete conversation"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Main Chat Canvas */}
      <div className="flex flex-1 flex-col bg-background">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div>
            <h1 className="text-sm font-semibold">{currentAgentName}</h1>
            <p className="text-[11px] text-muted">
              {activeConversation ? "Chatting with this agent in Hermes" : "New chats start with this agent"}
            </p>
          </div>
          <button
            onClick={handleNewChat}
            className="lg:hidden inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs"
          >
            <Plus className="h-3.5 w-3.5" /> New
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.length === 0 && !streamText && (
            <div className="flex h-full items-center justify-center text-center">
              <div className="max-w-md space-y-2">
                <p className="text-sm font-medium">Start a conversation with Wilson</p>
                <p className="text-xs text-muted">
                  All responses, tool executions, and memory updates are powered directly by your Lightsail Wilson Agent runtime.
                </p>
              </div>
            </div>
          )}

          {messages.map((m) => (
            <div key={m.id} className={`flex ${m.sender_type === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`group relative max-w-3xl rounded-lg px-4 py-3 text-sm ${
                  m.sender_type === "user"
                    ? "bg-[#d4af37] text-black font-medium"
                    : "border border-border bg-card text-foreground"
                }`}
              >
                {m.sender_type === "user" ? (
                  <div className="whitespace-pre-wrap">{m.content}</div>
                ) : (
                  <div className="prose prose-invert prose-sm max-w-none">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                  </div>
                )}
                {m.sender_type === "assistant" && (
                  <button
                    onClick={() => copyText(m.id, m.content)}
                    className="mt-2 inline-flex items-center gap-1 text-[11px] text-muted hover:text-foreground"
                  >
                    {copiedId === m.id ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                    {copiedId === m.id ? "Copied" : "Copy"}
                  </button>
                )}
              </div>
            </div>
          ))}

          {activeTool && (
            <div className="flex items-center gap-2 text-xs text-amber-400">
              <Wrench className="h-3.5 w-3.5 animate-spin" />
              <span>Executing tool: {activeTool}...</span>
            </div>
          )}

          {streamText && (
            <div className="flex justify-start">
              <div className="max-w-3xl rounded-lg border border-border bg-card px-4 py-3 text-sm">
                <div className="prose prose-invert prose-sm max-w-none">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{streamText}</ReactMarkdown>
                </div>
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
              {error}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <form onSubmit={handleSend} className="border-t border-border p-3">
          <div className="mx-auto flex max-w-4xl items-center gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Message Wilson Agent..."
              disabled={streaming}
              className="flex-1 rounded-md border border-border bg-card px-3 py-2.5 text-sm outline-none focus:border-indigo-500"
            />
            {streaming ? (
              <button
                type="button"
                onClick={handleStop}
                className="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-4 py-2.5 text-xs font-medium text-white hover:bg-red-500"
              >
                <Square className="h-3.5 w-3.5" /> Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#d4af37] px-4 py-2.5 text-xs font-semibold text-black hover:bg-[#e2be4b] disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" /> Send
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
