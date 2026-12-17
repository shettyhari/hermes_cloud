"use client";

import React from "react";
import {
  Activity,
  Bot,
  Boxes,
  Brain,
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

interface NavItem {
  id: NavSection;
  label: string;
  icon: React.ElementType;
}

const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "Workspace",
    items: [
      { id: "overview", label: "Overview", icon: LayoutGrid },
      { id: "chat", label: "Chat", icon: Sparkles },
      { id: "conversations", label: "Conversations", icon: MessageSquare },
    ],
  },
  {
    label: "Agents",
    items: [
      { id: "agents", label: "Agents", icon: Boxes },
      { id: "keys", label: "API Keys", icon: KeyRound },
      { id: "skills", label: "Skills & Tools", icon: Wrench },
      { id: "memory", label: "Memory", icon: Brain },
      { id: "agent", label: "Runtime", icon: Bot },
    ],
  },
  {
    label: "System",
    items: [
      { id: "integrations", label: "Integrations", icon: Network },
      { id: "monitoring", label: "Infrastructure", icon: Server },
      { id: "settings", label: "Settings", icon: SlidersHorizontal },
    ],
  },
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

function initials(name: string) {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase())
      .join("") || "?"
  );
}

/** Brand mark: the one place the lavender accent is used as a fill. */
function BrandMark({ size = "md" }: { size?: "sm" | "md" }) {
  const box = size === "sm" ? "h-6 w-6" : "h-7 w-7";
  return (
    <div className={`flex ${box} shrink-0 items-center justify-center rounded-md bg-primary text-on-primary`}>
      <Command className="h-3.5 w-3.5" />
    </div>
  );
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
      {/* Workspace header */}
      <div className="flex h-14 items-center justify-between gap-2 px-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <BrandMark />
          <div className="min-w-0">
            <div className="truncate text-[14px] font-semibold leading-tight tracking-tight">Wilson Cloud</div>
            <div className="truncate text-[11px] leading-tight text-muted">Private AI workspace</div>
          </div>
        </div>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded-md p-1 text-muted hover:bg-surface-2 hover:text-foreground md:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-3">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-2.5 pb-1 text-[12px] font-medium tracking-[0.02em] text-ink-tertiary">{group.label}</div>
            <div className="space-y-px">
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive = active === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      onSelect(item.id);
                      setMobileOpen(false);
                    }}
                    aria-current={isActive ? "page" : undefined}
                    className={`flex h-8 w-full items-center gap-2.5 rounded-md px-2.5 text-left text-[13px] transition-colors ${
                      isActive
                        ? "bg-surface-2 font-medium text-foreground"
                        : "text-ink-muted hover:bg-surface-1 hover:text-foreground"
                    }`}
                  >
                    <Icon className={`h-4 w-4 shrink-0 ${isActive ? "text-foreground" : "text-muted"}`} />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* Account */}
      <div className="border-t border-border p-2.5">
        <div className="flex items-center gap-2.5 rounded-md px-2 py-1.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-surface-3 text-[11px] font-semibold text-ink-muted">
            {initials(user.full_name)}
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-[13px] font-medium">{user.full_name}</div>
            <div className="flex items-center gap-1.5 truncate text-[11px] text-muted">
              <Activity className="h-3 w-3 text-success" />
              {user.role_name.replace(/_/g, " ")}
            </div>
          </div>
          <button
            onClick={onToggleTheme}
            className="rounded-md p-1.5 text-muted hover:bg-surface-2 hover:text-foreground"
            title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
            aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
          >
            {darkMode ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
          <button
            onClick={onLogout}
            className="rounded-md p-1.5 text-muted hover:bg-danger/10 hover:text-danger"
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <div className="fixed left-0 top-0 z-30 flex h-12 w-full items-center justify-between border-b border-border bg-background px-3 md:hidden">
        <button
          onClick={() => setMobileOpen(true)}
          className="rounded-md p-1.5 text-ink-muted hover:bg-surface-2"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <span className="flex items-center gap-2 text-[14px] font-semibold tracking-tight">
          <BrandMark size="sm" /> Wilson Cloud
        </span>
        <span className="w-8" />
      </div>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="w-64">{navContent}</div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 md:block">{navContent}</aside>
    </>
  );
}
