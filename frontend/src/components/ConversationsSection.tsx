"use client";

import React, { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { apiFetch, Conversation, Message } from "@/lib/api";

export function ConversationsSection() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [channel, setChannel] = useState<string>("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);

  const load = async () => {
    const params = new URLSearchParams();
    if (channel) params.set("channel_code", channel);
    if (query) params.set("q", query);
    const list = await apiFetch<Conversation[]>(`/api/conversations?${params.toString()}`);
    setConversations(list);
  };

  useEffect(() => {
    load();
  }, [channel]);

  const inspect = async (conv: Conversation) => {
    setSelected(conv);
    const msgs = await apiFetch<Message[]>(`/api/chat/conversations/${conv.id}/messages`);
    setMessages(msgs);
  };

  return (
    <div className="space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Conversations.</h1>
        <p className="text-xs text-muted">Unified conversation history across Web Dashboard, Telegram, and WhatsApp</p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && load()}
            placeholder="Search by title..."
            className="w-full rounded-md border border-border bg-card py-2 pl-8 pr-3 text-xs outline-none"
          />
        </div>
        <select
          value={channel}
          onChange={(e) => setChannel(e.target.value)}
          className="rounded-md border border-border bg-card px-3 py-2 text-xs outline-none"
        >
          <option value="">All Channels</option>
          <option value="dashboard">Web Dashboard</option>
          <option value="telegram">Telegram</option>
          <option value="whatsapp">WhatsApp</option>
        </select>
        <button onClick={load} className="rounded-full bg-[#d4af37] px-4 py-2 text-xs font-semibold text-black">
          Filter
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-border bg-card p-3 space-y-2 max-h-[560px] overflow-y-auto">
          {conversations.length === 0 ? (
            <p className="p-2 text-xs text-muted">No conversations match this filter.</p>
          ) : (
            conversations.map((c) => (
              <button
                key={c.id}
                onClick={() => inspect(c)}
                className={`w-full rounded-md border p-3 text-left text-xs ${
                  selected?.id === c.id ? "border-[#d4af37]/50 bg-[#d4af37]/10" : "border-border bg-background"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="rounded bg-[#d4af37]/15 px-1.5 py-0.5 text-[10px] font-mono text-[#d4af37]">
                    {c.channel_code}
                  </span>
                  <span className="text-[10px] text-muted">{c.message_count} msgs</span>
                </div>
                <div className="mt-1.5 truncate font-medium">{c.title}</div>
                <div className="mt-0.5 truncate text-[11px] text-muted">{c.user_email}</div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-2 rounded-lg border border-border bg-card p-4 space-y-3 max-h-[560px] overflow-y-auto">
          {!selected ? (
            <p className="text-xs text-muted">Select a conversation to inspect messages and Wilson session ID.</p>
          ) : (
            <>
              <div className="border-b border-border pb-2">
                <div className="text-sm font-medium">{selected.title}</div>
                <div className="text-[11px] font-mono text-muted">
                  Session: {selected.hermes_session_key || "N/A"}
                </div>
              </div>
              <div className="space-y-2">
                {messages.map((m) => (
                  <div key={m.id} className="rounded-md border border-border bg-background p-3 text-xs">
                    <div className="flex justify-between text-[10px] text-muted mb-1">
                      <span className="uppercase font-semibold">{m.sender_type}</span>
                      <span>
                        {m.delivery_status} • {new Date(m.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div className="whitespace-pre-wrap">{m.content}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
