"use client";

import React, { useEffect, useState } from "react";
import { Clock, Power, ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { apiFetch, User } from "@/lib/api";

interface ApprovalItem {
  id: string;
  request_type: string;
  channel_code: string;
  external_identifier: string;
  display_name?: string;
  status: string;
  created_at: string;
}

interface ScheduledTaskItem {
  id: string;
  name: string;
  task_type: string;
  cron_expression: string;
  is_enabled: boolean;
  last_run_at?: string | null;
  last_status?: string | null;
  next_run_at?: string | null;
  config: Record<string, unknown>;
  created_at: string;
}

export function SettingsSection() {
  const [users, setUsers] = useState<User[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [tasks, setTasks] = useState<ScheduledTaskItem[]>([]);
  const [sysSettings, setSysSettings] = useState<Record<string, { value: unknown; description?: string }>>({});
  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("standard_user");

  const [taskName, setTaskName] = useState("");
  const [taskType, setTaskType] = useState("agent_prompt");
  const [taskCron, setTaskCron] = useState("0 * * * *");

  const [msg, setMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const load = async () => {
    try {
      const [u, a, s, t] = await Promise.all([
        apiFetch<User[]>("/api/users"),
        apiFetch<ApprovalItem[]>("/api/approvals"),
        apiFetch<Record<string, { value: unknown; description?: string }>>("/api/settings"),
        apiFetch<ScheduledTaskItem[]>("/api/tasks").catch(() => [] as ScheduledTaskItem[]),
      ]);
      setUsers(u);
      setApprovals(a);
      setSysSettings(s);
      setTasks(t);
    } catch {
      // Standard users don't have admin settings access
    }
  };

  useEffect(() => {
    load();
  }, []);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch("/api/users", {
        method: "POST",
        body: JSON.stringify({ email: newEmail, full_name: newName, password: newPassword, role_name: newRole }),
      });
      setNewEmail("");
      setNewName("");
      setNewPassword("");
      setMsg({ type: "ok", text: "User created successfully." });
      await load();
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to create user" });
    }
  };

  const deleteUser = async (id: string, email: string) => {
    setMsg(null);
    try {
      await apiFetch(`/api/users/${id}`, { method: "DELETE" });
      setMsg({ type: "ok", text: `Deleted user ${email}.` });
      await load();
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to delete user" });
    }
  };

  const createTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!taskName.trim() || !taskCron.trim()) return;
    setMsg(null);
    try {
      await apiFetch("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          name: taskName.trim(),
          task_type: taskType.trim() || "agent_prompt",
          cron_expression: taskCron.trim(),
          is_enabled: true,
        }),
      });
      setTaskName("");
      setMsg({ type: "ok", text: "Scheduled task created." });
      await load();
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to create scheduled task" });
    }
  };

  const toggleTask = async (task: ScheduledTaskItem) => {
    setMsg(null);
    try {
      await apiFetch(`/api/tasks/${task.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled: !task.is_enabled }),
      });
      await load();
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to update task" });
    }
  };

  const deleteTask = async (id: string) => {
    setMsg(null);
    try {
      await apiFetch(`/api/tasks/${id}`, { method: "DELETE" });
      setMsg({ type: "ok", text: "Scheduled task deleted." });
      await load();
    } catch (err) {
      setMsg({ type: "err", text: err instanceof Error ? err.message : "Failed to delete task" });
    }
  };

  const decideApproval = async (id: string, decision: "approved" | "rejected") => {
    await apiFetch(`/api/approvals/${id}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    });
    await load();
  };

  return (
    <div className="space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Preferences.</h1>
        <p className="text-xs text-muted">RBAC user management, scheduled automation tasks, sender approvals, and system configuration</p>
      </div>

      {msg && (
        <div
          className={`rounded-md border px-3 py-2 text-xs ${
            msg.type === "ok"
              ? "border-[#d4af37]/30 bg-[#d4af37]/10 text-foreground"
              : "border-red-500/40 bg-red-500/10 text-red-400"
          }`}
        >
          {msg.text}
        </div>
      )}

      {/* Approval Requests */}
      <div className="rounded-lg border border-border bg-card p-4 space-y-3">
        <h2 className="text-sm font-medium flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-[#d4af37]" /> Channel Access Approval Queue
        </h2>
        {approvals.length === 0 ? (
          <p className="text-xs text-muted">No pending or past approval requests.</p>
        ) : (
          <div className="space-y-2">
            {approvals.map((a) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-background p-3 text-xs">
                <div>
                  <span className="font-mono text-[#d4af37]">{a.channel_code}</span> •{" "}
                  <span className="font-medium">{a.display_name || a.external_identifier}</span> ({a.external_identifier})
                </div>
                <div className="flex items-center gap-2">
                  {a.status === "pending" ? (
                    <>
                      <button
                        onClick={() => decideApproval(a.id, "approved")}
                        className="rounded bg-emerald-600 px-2.5 py-1 text-white hover:bg-emerald-500"
                      >
                        Approve
                      </button>
                      <button
                        onClick={() => decideApproval(a.id, "rejected")}
                        className="rounded bg-red-600 px-2.5 py-1 text-white hover:bg-red-500"
                      >
                        Reject
                      </button>
                    </>
                  ) : (
                    <span className="text-muted capitalize">{a.status}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* User Management */}
      <div className="rounded-lg border border-border bg-card p-4 space-y-4">
        <h2 className="text-sm font-medium flex items-center gap-2">
          <UserPlus className="h-4 w-4 text-[#d4af37]" /> Users ({users.length})
        </h2>
        <form onSubmit={createUser} className="grid gap-2 sm:grid-cols-5">
          <input
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            placeholder="Email"
            required
            className="rounded-md border border-border bg-background px-3 py-1.5 text-xs outline-none focus:border-[#d4af37]/60"
          />
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Full Name"
            required
            className="rounded-md border border-border bg-background px-3 py-1.5 text-xs outline-none focus:border-[#d4af37]/60"
          />
          <input
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="Password (8+ chars)"
            required
            className="rounded-md border border-border bg-background px-3 py-1.5 text-xs outline-none focus:border-[#d4af37]/60"
          />
          <select
            value={newRole}
            onChange={(e) => setNewRole(e.target.value)}
            className="rounded-md border border-border bg-background px-3 py-1.5 text-xs outline-none focus:border-[#d4af37]/60"
          >
            <option value="standard_user">standard_user</option>
            <option value="admin">admin</option>
            <option value="super_admin">super_admin</option>
          </select>
          <button type="submit" className="rounded-full bg-[#d4af37] px-3 py-1.5 text-xs font-semibold text-black hover:bg-[#e2be4b]">
            Add User
          </button>
        </form>

        <div className="space-y-1.5">
          {users.map((u) => (
            <div key={u.id} className="flex items-center justify-between rounded-md border border-border bg-background px-3 py-2 text-xs">
              <div>
                <span className="font-medium">{u.full_name}</span> <span className="text-muted">({u.email})</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded bg-[#d4af37]/15 px-2 py-0.5 font-mono text-[10px] text-[#d4af37]">{u.role_name}</span>
                <button
                  type="button"
                  onClick={() => deleteUser(u.id, u.email)}
                  className="rounded p-1 text-muted hover:bg-red-500/10 hover:text-red-400"
                  title={`Delete user ${u.email}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Scheduled Tasks */}
      <div className="rounded-lg border border-border bg-card p-4 space-y-4">
        <h2 className="text-sm font-medium flex items-center gap-2">
          <Clock className="h-4 w-4 text-[#d4af37]" /> Scheduled Tasks ({tasks.length})
        </h2>
        <form onSubmit={createTask} className="grid gap-2 sm:grid-cols-4">
          <input
            value={taskName}
            onChange={(e) => setTaskName(e.target.value)}
            placeholder="Task name (e.g. daily-digest)"
            required
            className="rounded-md border border-border bg-background px-3 py-1.5 text-xs outline-none focus:border-[#d4af37]/60"
          />
          <select
            value={taskType}
            onChange={(e) => setTaskType(e.target.value)}
            className="rounded-md border border-border bg-background px-3 py-1.5 text-xs outline-none focus:border-[#d4af37]/60"
          >
            <option value="agent_prompt">agent_prompt</option>
            <option value="memory_sync">memory_sync</option>
            <option value="health_check">health_check</option>
          </select>
          <input
            value={taskCron}
            onChange={(e) => setTaskCron(e.target.value)}
            placeholder="Cron (e.g. 0 * * * *)"
            required
            className="rounded-md border border-border bg-background px-3 py-1.5 font-mono text-xs outline-none focus:border-[#d4af37]/60"
          />
          <button type="submit" className="rounded-full bg-[#d4af37] px-3 py-1.5 text-xs font-semibold text-black hover:bg-[#e2be4b]">
            Create Task
          </button>
        </form>

        {tasks.length === 0 ? (
          <p className="text-xs text-muted">No scheduled tasks configured yet.</p>
        ) : (
          <div className="space-y-1.5">
            {tasks.map((t) => (
              <div key={t.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-background px-3 py-2 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{t.name}</span>
                  <span className="rounded bg-card px-1.5 py-0.5 font-mono text-[10px] text-muted">{t.task_type}</span>
                  <span className="font-mono text-[11px] text-[#d4af37]">{t.cron_expression}</span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggleTask(t)}
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${
                      t.is_enabled
                        ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-400"
                        : "border-border bg-card text-muted"
                    }`}
                  >
                    <Power className="h-2.5 w-2.5" />
                    {t.is_enabled ? "Enabled" : "Disabled"}
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteTask(t.id)}
                    className="rounded p-1 text-muted hover:bg-red-500/10 hover:text-red-400"
                    title={`Delete task ${t.name}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* System Settings */}
      <div className="rounded-lg border border-border bg-card p-4 space-y-2">
        <h2 className="text-sm font-medium">System & Retention Configuration</h2>
        <div className="grid gap-2 sm:grid-cols-3">
          {Object.entries(sysSettings).map(([k, v]) => (
            <div key={k} className="rounded-md border border-border bg-background p-3 text-xs">
              <div className="font-mono text-[#d4af37]">{k}</div>
              <div className="mt-1 font-semibold">{String(v.value)}</div>
              {v.description && <div className="mt-0.5 text-[11px] text-muted">{v.description}</div>}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
