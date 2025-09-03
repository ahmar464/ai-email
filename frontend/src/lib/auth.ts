// Simple client-side session store using localStorage
"use client";

import { Session } from "./types";

const KEY = "ai_email_session";

export function saveSession(session: Session) {
  localStorage.setItem(KEY, JSON.stringify(session));
}

export function getSession(): Session | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Session;
  } catch {
    return null;
  }
}

export function getAccessToken(): string | null {
  const s = getSession();
  return s?.tokens?.access ?? null;
}

export function clearSession() {
  localStorage.removeItem(KEY);
}
