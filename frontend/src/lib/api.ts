// frontend/src/lib/api.ts
import {
  Company,
  Session,
  Tokens,
  User,
  EmailLite,
  DraftResponse,
} from "./types";
import { getAccessToken, saveSession } from "./auth";

const BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

async function authFetch<T>(path: string, opts?: RequestInit): Promise<T> {
  const token = getAccessToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(opts?.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${BASE}${path}`, { ...opts, headers });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return res.json();
}

// ---- Auth ----
export const authApi = {
  async registerCompany(payload: {
    email: string;
    password: string;
    company_name: string;
  }): Promise<Session> {
    const data = await authFetch<{
      company: Company;
      user: User;
      tokens: Tokens;
    }>("/api/auth/register-company/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const session: Session = {
      user: data.user,
      company: data.company,
      tokens: data.tokens,
    };
    saveSession(session);
    return session;
  },
  async joinCompany(payload: {
    email: string;
    password: string;
    join_code: string;
  }): Promise<Session> {
    const data = await authFetch<{
      company: Company;
      user: User;
      tokens: Tokens;
    }>("/api/auth/join-company/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const session: Session = {
      user: data.user,
      company: data.company,
      tokens: data.tokens,
    };
    saveSession(session);
    return session;
  },
  async login(payload: { email: string; password: string }): Promise<Session> {
    const data = await authFetch<{
      user: User;
      company?: Company;
      tokens: Tokens;
    }>("/api/auth/login/", { method: "POST", body: JSON.stringify(payload) });
    const session: Session = {
      user: data.user,
      company: data.company,
      tokens: data.tokens,
    };
    saveSession(session);
    return session;
  },
};

// ---- OAuth helpers used by dashboard ----
export const oauthApi = {
  async googleStart(): Promise<{ auth_url: string }> {
    return authFetch("/api/oauth/google/start/");
  },
};

// ---- Gmail / Emails ----
export const gmailApi = {
  async importRecent(max = 5, query = "in:inbox newer_than:7d") {
    return authFetch<{
      saved: number;
      skipped: number;
      drafted: number;
      sent: number;
      items: unknown[];
    }>("/api/gmail/import-recent/", {
      method: "POST",
      body: JSON.stringify({ max, query }),
    });
  },
  async reply(emailId: number, subject?: string, body?: string) {
    return authFetch<{ ok: boolean; message_id: string }>(
      `/api/gmail/reply/${emailId}/`,
      { method: "POST", body: JSON.stringify({ subject, body }) }
    );
  },
};

export const emailsApi = {
  async listRecent(limit = 5): Promise<{ items: EmailLite[] }> {
    return authFetch(`/api/emails/recent/?limit=${limit}`);
  },
};

// ---- AI ----
export const aiApi = {
  async draft(emailId: number): Promise<DraftResponse> {
    return authFetch(`/api/ai/draft/${emailId}/`, { method: "POST" });
  },
};
export const rulesApi = {
  async get() {
    return authFetch("/api/ai/rules/");
  },
  async save(payload: {
    tone?: string;
    style?: string;
    auto_send?: boolean;
    escalation_keywords?: string[] | string;
    max_tokens?: number;
  }) {
    return authFetch("/api/ai/rules/", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },
};
export const eventsApi = {
  async recent(limit = 20) {
    return authFetch(`/api/events/recent/?limit=${limit}`);
  },
};

// ---- HubSpot ----
export const hubspotApi = {
  async status() {
    return authFetch("/api/hubspot/status/");
  },
  async start(): Promise<{ auth_url: string }> {
    return authFetch("/api/hubspot/oauth/start/");
  },
};

// ---- Admin ----
export const adminApi = {
  async outgoing(limit = 50) {
    return authFetch(`/api/admin/outgoing/?limit=${limit}`);
  },
};
