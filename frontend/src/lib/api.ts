export interface User {
  id: string;
  email: string;
  full_name: string;
  role_name: string;
  is_active: boolean;
  telegram_user_id?: string | null;
  whatsapp_phone?: string | null;
  last_login_at?: string | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  channel_code: string;
  user_email: string;
  user_name: string;
  status: string;
  hermes_session_key?: string | null;
  agent_id?: string | null;
  agent_name?: string | null;
  last_message_at: string;
  created_at: string;
  message_count: number;
}

export interface Message {
  id: string;
  conversation_id: string;
  sender_type: "user" | "assistant" | "system" | "tool";
  content: string;
  attachments: unknown[];
  external_message_id?: string | null;
  delivery_status: string;
  error_message?: string | null;
  created_at: string;
}

export interface HermesAgent {
  id: string;
  display_name: string;
  description?: string | null;
  profile_name: string;
  provider?: string | null;
  provider_label?: string | null;
  model?: string | null;
  system_prompt?: string | null;
  is_default: boolean;
  status: "ready" | "provisioning" | "error";
  last_error?: string | null;
  last_applied_at?: string | null;
  owner_user_id: string;
  owner_email?: string | null;
  created_at: string;
  hermes_env_keys?: string[];
}

export interface ProviderInfo {
  id: string;
  label: string;
  env_var: string;
  key_hint: string;
  suggested_models: string[];
  has_key: boolean;
}

export interface ProviderCredentialInfo {
  provider: string;
  provider_label: string;
  label?: string | null;
  key_preview: string;
  last_verify_status?: "valid" | "invalid" | null;
  last_verified_at?: string | null;
  updated_at: string;
}

export async function apiFetch<T = unknown>(path: string, init?: RequestInit): Promise<T> {
  const token = typeof window !== "undefined" ? localStorage.getItem("hermes_token") : null;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init?.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });

  if (res.status === 401 && typeof window !== "undefined" && !path.includes("/auth/login")) {
    localStorage.removeItem("hermes_token");
  }

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }

  return res.json() as Promise<T>;
}
