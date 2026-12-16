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
