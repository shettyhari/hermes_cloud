"use client";

import React from "react";
import {
  Activity,
  Bot,
  Boxes,
  Brain,
  CheckCircle2,
  Command,
  KeyRound,
  LayoutGrid,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Network,
  Server,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Wrench,
  X,
} from "lucide-react";
import { User } from "@/lib/api";

export type NavSection =
  | "overview"
  | "chat"
  | "agent"
  | "agents"
  | "keys"
  | "conversations"
  | "integrations"
  | "memory"
  | "skills"
  | "monitoring"
  | "settings";

const NAV_ITEMS: { id: NavSection; label: string; icon: React.ElementType }[] = [
  { id: "overview", label: "Command Center", icon: LayoutGrid },
  { id: "chat", label: "AI Workspace", icon: Sparkles },
  { id: "agents", label: "Agents", icon: Boxes },
  { id: "keys", label: "API Keys", icon: KeyRound },
  { id: "agent", label: "Runtime Control", icon: Bot },
  { id: "conversations", label: "Conversations", icon: MessageSquare },
  { id: "integrations", label: "Integrations", icon: Network },
  { id: "memory", label: "Intelligence", icon: Brain },
  { id: "skills", label: "Skills & Tools", icon: Wrench },
  { id: "monitoring", label: "Infrastructure", icon: Server },
  { id: "settings", label: "Preferences", icon: SlidersHorizontal },
];

interface SidebarProps {
  active: NavSection;
  onSelect: (section: NavSection) => void;
  user: User;
  onLogout: () => void;
  darkMode: boolean;
  onToggleTheme: () => void;
  mobileOpen: boolean;
  setMobileOpen: (v: boolean) => void;
}

export function Sidebar({
  active,
  onSelect,
  user,
  onLogout,
  darkMode,
  onToggleTheme,
  mobileOpen,
  setMobileOpen,
}: SidebarProps) {
  const navContent = (
    <div className="flex h-full flex-col border-r border-border bg-background">
      {/* Brand Header */}
      <div className="flex items-center justify-between border-b border-border px-4 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#d4af37]/30 bg-[#17140e] text-[#d4af37]">
            <Command className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-[0.14em] uppercase">WILSON</div>
            <div className="text-[9px] tracking-[0.22em] uppercase text-muted">CLOUD/PRIVATEAI</div>
          </div>
        </div>
        <span className="hidden sm:inline-flex rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-0.5 text-[9px] font-semibold tracking-wider uppercase text-emerald-400">
          SYSTEM READY
        </span>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded-md p-1 text-muted hover:bg-card md:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Private Workspace Banner */}
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div>
          <div className="text-[9px] tracking-[0.18em] uppercase text-muted">PRIVATE WORKSPACE</div>
          <div className="text-xs font-medium mt-0.5">Executive Control Suite</div>
        </div>
        <div className="flex items-center gap-1 text-[9px] tracking-wider uppercase text-muted">
          <CheckCircle2 className="h-3 w-3 text-[#d4af37]" />
          <span className="hidden xl:inline">SECURE</span>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = active === item.id;
          return (
            <button
              key={item.id}
              onClick={() => {
                onSelect(item.id);
                setMobileOpen(false);
              }}
              className={`group relative flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left text-[13px] transition-all ${
                isActive
                  ? "bg-[#d4af37]/10 font-medium text-foreground border border-[#d4af37]/20"
                  : "text-muted hover:bg-card hover:text-foreground border border-transparent"
              }`}
            >
              <span className="flex items-center gap-3">
                <Icon className={`h-4 w-4 shrink-0 ${isActive ? "text-[#d4af37]" : "text-muted group-hover:text-foreground"}`} />
                <span>{item.label}</span>
              </span>
              {isActive && <span className="h-4 w-0.5 rounded-full bg-[#d4af37]" />}
            </button>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="border-t border-border p-3 space-y-2.5">
        <div className="flex items-center justify-between rounded-lg border border-border bg-card px-3 py-2">
          <div className="min-w-0">
            <div className="truncate text-xs font-medium">{user.full_name}</div>
            <div className="truncate text-[10px] tracking-wide uppercase text-muted">{user.role_name}</div>
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={onToggleTheme}
              className="rounded-md p-1.5 text-muted hover:bg-background hover:text-foreground"
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            >
              {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
            <button
              onClick={onLogout}
              className="rounded-md p-1.5 text-muted hover:bg-red-500/10 hover:text-red-400"
              title="Sign Out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
        <div className="flex items-center justify-between px-1 text-[10px] text-muted">
          <div>
            <div className="font-semibold tracking-wider uppercase text-foreground/80">WILSON CLOUD</div>
            <div>Private AI Infrastructure • v1.0</div>
          </div>
          <CheckCircle2 className="h-3.5 w-3.5 text-[#d4af37]/80" />
        </div>
      </div>
    </div>
  );

  return (
    <>
      <div className="fixed left-0 top-0 z-30 flex h-12 w-full items-center justify-between border-b border-border bg-background px-4 md:hidden">
        <button onClick={() => setMobileOpen(true)} className="rounded-md p-1.5 hover:bg-card" aria-label="Open menu">
          <Menu className="h-5 w-5" />
        </button>
        <span className="text-xs font-semibold tracking-[0.14em] uppercase">WILSON CLOUD</span>
        <span className="rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2 py-0.5 text-[9px] text-emerald-400">
          READY
        </span>
      </div>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="w-72">{navContent}</div>
          <div className="flex-1 bg-black/60 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <aside className="hidden w-72 shrink-0 md:block">{navContent}</aside>
    </>
  );
}
