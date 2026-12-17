"use client";

import React, { useEffect, useState } from "react";
import { Command } from "lucide-react";
import { apiFetch, User } from "@/lib/api";
import { NavSection, Sidebar } from "@/components/Sidebar";
import { OverviewSection } from "@/components/OverviewSection";
import { ChatSection } from "@/components/ChatSection";
import { AgentSection } from "@/components/AgentSection";
import { AgentsSection } from "@/components/AgentsSection";
import { ApiKeysSection } from "@/components/ApiKeysSection";
import { SkillsSection } from "@/components/SkillsSection";
import { MemorySection } from "@/components/MemorySection";
import { ConversationsSection } from "@/components/ConversationsSection";
import { IntegrationsSection } from "@/components/IntegrationsSection";
import { MonitoringSection } from "@/components/MonitoringSection";
import { SettingsSection } from "@/components/SettingsSection";

export default function HomePage() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [active, setActive] = useState<NavSection>("overview");
  const [darkMode, setDarkMode] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiFetch<User>("/api/auth/me")
      .then((u) => setUser(u))
      .catch(() => setUser(null))
      .finally(() => setCheckingAuth(false));
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
  }, [darkMode]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    setSubmitting(true);
    try {
      const res = await apiFetch<{ access_token: string; user: User }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      localStorage.setItem("hermes_token", res.access_token);
      setUser(res.user);
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    localStorage.removeItem("hermes_token");
    setUser(null);
  };

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted">
        Initializing Wilson Cloud...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background px-4">
        <div className="w-full max-w-sm rounded-2xl border border-border bg-card p-7 shadow-2xl space-y-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#d4af37]/30 bg-[#17140e] text-[#d4af37]">
              <Command className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-[0.14em] uppercase">WILSON</h1>
              <p className="text-[10px] tracking-[0.2em] uppercase text-muted">CLOUD/PRIVATEAI</p>
            </div>
          </div>

          <form onSubmit={handleLogin} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@wilsoncloud.com"
                className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-[#d4af37]/60"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-muted">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm outline-none focus:border-[#d4af37]/60"
              />
            </div>
            {loginError && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2 text-xs text-red-400">
                {loginError}
              </div>
            )}
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-full bg-[#d4af37] py-2.5 text-xs font-semibold tracking-wide uppercase text-black hover:bg-[#e2be4b] disabled:opacity-50"
            >
              {submitting ? "Authenticating..." : "Enter Control Suite"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <Sidebar
        active={active}
        onSelect={setActive}
        user={user}
        onLogout={handleLogout}
        darkMode={darkMode}
        onToggleTheme={() => setDarkMode((d) => !d)}
        mobileOpen={mobileOpen}
        setMobileOpen={setMobileOpen}
      />
      <main className="flex-1 pt-12 md:pt-0 overflow-y-auto">
        {active === "overview" && <OverviewSection />}
        {active === "chat" && <ChatSection />}
        {active === "agents" && <AgentsSection onOpenKeys={() => setActive("keys")} />}
        {active === "keys" && <ApiKeysSection />}
        {active === "agent" && <AgentSection />}
        {active === "skills" && <SkillsSection />}
        {active === "memory" && <MemorySection />}
        {active === "conversations" && <ConversationsSection />}
        {active === "integrations" && <IntegrationsSection />}
        {active === "monitoring" && <MonitoringSection />}
        {active === "settings" && <SettingsSection />}
      </main>
    </div>
  );
}
