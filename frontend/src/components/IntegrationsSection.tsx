"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Plug, RefreshCw, Webhook } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface IntegrationItem {
  id: string;
  channel_code: string;
  provider_name: string;
  is_enabled: boolean;
  is_configured: boolean;
  connection_status: string;
  config_metadata: Record<string, unknown>;
  last_activity_at?: string | null;
  last_error?: string | null;
}

export function IntegrationsSection() {
  const [items, setItems] = useState<IntegrationItem[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = async () => {
    const res = await apiFetch<{ integrations: IntegrationItem[] }>("/api/integrations");
    setItems(res.integrations);
  };

  useEffect(() => {
    load();
  }, []);

  const toggle = async (item: IntegrationItem) => {
    await apiFetch(`/api/integrations/${item.provider_name}`, {
      method: "PATCH",
      body: JSON.stringify({ is_enabled: !item.is_enabled }),
    });
    await load();
  };

  const testConn = async (provider: string) => {
    setFeedback(null);
    try {
      const res = await apiFetch<{ ok: boolean }>(`/api/integrations/${provider}/test`, { method: "POST" });
      setFeedback(`${provider} connection test: ${res.ok ? "SUCCESS" : "NOT CONNECTED"}`);
      await load();
    } catch (e) {
      setFeedback(e instanceof Error ? e.message : "Test failed");
    }
  };

  const setTelegramWebhook = async () => {
    setFeedback(null);
    try {
      const res = await apiFetch<{ ok: boolean; description?: string }>("/api/integrations/telegram/set-webhook", {
        method: "POST",
      });
      setFeedback(`Telegram setWebhook: ${res.ok ? "Registered" : res.description || "Failed"}`);
    } catch (e) {
      setFeedback(e instanceof Error ? e.message : "Webhook setup failed");
    }
  };

  return (
    <div className="space-y-6 p-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Integrations.</h1>
          <p className="text-xs text-muted">Manage Telegram Bot, WhatsApp Business Cloud API, and OpenAI connections</p>
        </div>
        <button onClick={load} className="rounded-md border border-border bg-card p-2 hover:bg-background">
          <RefreshCw className="h-4 w-4" />
        </button>
      </div>

      {feedback && (
        <div className="rounded-md border border-indigo-500/30 bg-indigo-500/10 px-3 py-2 text-xs">{feedback}</div>
      )}

      <div className="grid gap-4 md:grid-cols-3">
        {items.map((item) => (
          <div key={item.id} className="rounded-lg border border-border bg-card p-4 flex flex-col justify-between space-y-4">
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-sm font-semibold">
                  <Plug className="h-4 w-4 text-[#d4af37]" />
                  {item.provider_name}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                    item.connection_status === "connected"
                      ? "bg-emerald-500/15 text-emerald-400"
                      : "bg-zinc-500/20 text-zinc-400"
                  }`}
                >
                  {item.connection_status}
                </span>
              </div>

              <div className="text-xs text-muted space-y-1">
                <div>Configured: {item.is_configured ? "Yes" : "No (check .env)"}</div>
                <div>Last Activity: {item.last_activity_at ? new Date(item.last_activity_at).toLocaleString() : "Never"}</div>
                {item.last_error && <div className="text-red-400 break-words">Error: {item.last_error}</div>}
              </div>
            </div>

            <div className="flex flex-wrap gap-2 pt-2 border-t border-border">
              <button
                onClick={() => toggle(item)}
                className="rounded-md border border-border bg-background px-2.5 py-1.5 text-xs hover:bg-card"
              >
                {item.is_enabled ? "Disable" : "Enable"}
              </button>
              <button
                onClick={() => testConn(item.provider_name)}
                className="inline-flex items-center gap-1 rounded-full bg-[#d4af37] px-3 py-1.5 text-xs font-semibold text-black hover:bg-[#e2be4b]"
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Test
              </button>
              {item.provider_name === "telegram_bot_api" && (
                <button
                  onClick={setTelegramWebhook}
                  className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2.5 py-1.5 text-xs hover:bg-card"
                >
                  <Webhook className="h-3.5 w-3.5" /> Set Webhook
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
