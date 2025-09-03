"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Button from "@/components/Button";
import { getSession } from "@/lib/auth";
import {
  emailsApi,
  aiApi,
  gmailApi,
  rulesApi,
  eventsApi,
  hubspotApi,
  adminApi,
  oauthApi,
} from "@/lib/api";
import type { Session } from "@/lib/types";
import type { EmailLite } from "@/lib/types";
import { Tabs } from "@/components/ui/Tabs";
import Modal from "@/components/ui/Modal";
import DraftModal from "@/components/DraftModal";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

export default function DashboardPage() {
  const router = useRouter();
  const params = useSearchParams();

  // Session
  const [session, setSession] = useState<Session | null>(null);

  // Tabs
  const initialTab = useMemo(() => params.get("tab") || "inbox", [params]);
  const [activeTab, setActiveTab] = useState<string>(initialTab);
  useEffect(() => {
    // keep URL in sync for deep-link
    const url = new URL(window.location.href);
    url.searchParams.set("tab", activeTab);
    window.history.replaceState({}, "", url.toString());
  }, [activeTab]);

  // Inbox
  const [emails, setEmails] = useState<EmailLite[]>([]);
  const [loadingList, setLoadingList] = useState(false);

  // AI Rules / Events / HubSpot
  const [rules, setRules] = useState<unknown>(null);
  const [events, setEvents] = useState<unknown[]>([]);
  const [savingRules, setSavingRules] = useState(false);
  const [hsStatus, setHsStatus] = useState<unknown>(null);

  // Admin Outgoing
  const [outgoing, setOutgoing] = useState<unknown[]>([]);
  const [loadingOutgoing, setLoadingOutgoing] = useState(false);

  // Modals
  const [draftOpen, setDraftOpen] = useState(false);
  const [draftEmailId, setDraftEmailId] = useState<number | null>(null);
  const [viewOpen, setViewOpen] = useState(false);
  const [viewEmail, setViewEmail] = useState<EmailLite | null>(null);

  useEffect(() => {
    const s = getSession();
    if (!s) router.push("/login");
    else setSession(s);
  }, [router]);

  const googleConnected = params.get("google") === "connected";
  const hubspotConnected = params.get("hubspot") === "connected";

  async function connectGmail() {
    const { auth_url } = await oauthApi.googleStart();
    window.location.href = auth_url;
  }

  async function connectHubSpot() {
    try {
      const { auth_url } = await hubspotApi.start();
      window.location.href = auth_url;
    } catch (e: any) {
      alert(e.message || "Failed to start HubSpot OAuth");
    }
  }

  // -------- Data loaders --------
  async function refreshEmails() {
    setLoadingList(true);
    try {
      const imp = await gmailApi.importRecent(5, "in:inbox newer_than:7d");
      const list = await emailsApi.listRecent(5);
      setEmails(list.items);
      await loadRulesEventsAndHubSpot();
      alert(
        `Imported: saved=${imp.saved}, skipped=${imp.skipped}, drafted=${imp.drafted}, sent=${imp.sent}`
      );
    } catch (e: any) {
      alert(e.message || "Failed to load emails");
    } finally {
      setLoadingList(false);
    }
  }

  async function loadOutgoing() {
    if (!session || session.user.role !== "admin") return;
    setLoadingOutgoing(true);
    try {
      const res = await adminApi.outgoing(50);
      setOutgoing(res.items || []);
    } catch (e: any) {
      console.error(e);
    } finally {
      setLoadingOutgoing(false);
    }
  }

  async function loadRulesEventsAndHubSpot() {
    try {
      const r = await rulesApi.get();
      setRules(r);
    } catch {}
    try {
      const ev = await eventsApi.recent(20);
      setEvents(ev.items || []);
    } catch {}
    try {
      const hs = await hubspotApi.status();
      setHsStatus(hs);
    } catch {}
  }

  useEffect(() => {
    if (session) {
      loadRulesEventsAndHubSpot();
      loadOutgoing();
    }
  }, [session, hubspotConnected]);

  // -------- Draft (inline send still available via modal) --------
  async function draftFor(id: number) {
    setDraftEmailId(id);
    setDraftOpen(true);
  }

  // -------- Rules form --------
  async function saveRules(e: React.FormEvent) {
    e.preventDefault();
    setSavingRules(true);
    const form = e.target as HTMLFormElement;
    const fd = new FormData(form);
    const payload = {
      tone: String(fd.get("tone") || ""),
      style: String(fd.get("style") || ""),
      auto_send: fd.get("auto_send") === "on",
      escalation_keywords: String(fd.get("escalation") || "")
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      max_tokens: Number(fd.get("max_tokens") || 600),
    };
    try {
      await rulesApi.save(payload);
      alert("AI rules saved");
      await loadRulesEventsAndHubSpot();
    } catch (err: any) {
      alert(err.message || "Failed to save rules");
    } finally {
      setSavingRules(false);
    }
  }

  // -------- Render helpers --------
  function renderConnections() {
    return (
      <div style={{ display: "grid", gap: 16, maxWidth: 560 }}>
        <div style={{ border: "1px solid #eee", borderRadius: 8, padding: 12 }}>
          <h4>Google (Gmail)</h4>
          {googleConnected ? (
            <p style={{ color: "green" }}>Gmail connected ✅</p>
          ) : (
            <Button onClick={connectGmail}>Connect Gmail</Button>
          )}
        </div>
        <div style={{ border: "1px solid #eee", borderRadius: 8, padding: 12 }}>
          <h4>HubSpot</h4>
          {hsStatus?.connected ? (
            <p style={{ color: "green" }}>Connected ✅</p>
          ) : (
            <Button onClick={connectHubSpot}>Connect HubSpot</Button>
          )}
        </div>
      </div>
    );
  }

  function renderInbox() {
    return (
      <div>
        <div style={{ display: "flex", gap: 8 }}>
          <Button onClick={refreshEmails} disabled={loadingList}>
            {loadingList ? "Loading..." : "Import & List last 5"}
          </Button>
        </div>

        {emails.length > 0 ? (
          <ul style={{ listStyle: "none", padding: 0, marginTop: 12 }}>
            {emails.map((e) => (
              <li
                key={e.id}
                style={{
                  border: "1px solid #eee",
                  borderRadius: 8,
                  padding: 12,
                  marginBottom: 8,
                }}
              >
                <div style={{ fontWeight: 600 }}>{e.subject}</div>
                <div style={{ fontSize: 12, color: "#555" }}>
                  From: {e.from} • {new Date(e.received_at).toLocaleString()}
                </div>
                <div style={{ margin: "6px 0 10px", color: "#444" }}>
                  {e.snippet}
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <Button onClick={() => draftFor(e.id)}>Draft</Button>
                  <Button
                    onClick={() => {
                      setViewEmail(e);
                      setViewOpen(true);
                    }}
                  >
                    View
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p style={{ marginTop: 12, color: "#555" }}>No emails loaded yet.</p>
        )}
      </div>
    );
  }

  function renderRules() {
    return (
      <form
        onSubmit={saveRules}
        style={{ display: "grid", gap: 8, maxWidth: 520 }}
      >
        <label>
          Tone
          <input
            name="tone"
            defaultValue={rules?.tone || "polite"}
            placeholder="polite | friendly | formal"
          />
        </label>
        <label>
          Style
          <input
            name="style"
            defaultValue={rules?.style || "concise"}
            placeholder="concise | detailed"
          />
        </label>
        <label>
          Escalation keywords (comma-separated)
          <input
            name="escalation"
            defaultValue={(rules?.escalation_keywords || []).join(", ")}
          />
        </label>
        <label>
          Max tokens
          <input
            name="max_tokens"
            type="number"
            defaultValue={rules?.max_tokens ?? 600}
          />
        </label>
        <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <input
            type="checkbox"
            name="auto_send"
            defaultChecked={!!rules?.auto_send}
          />
          Auto-send when safe
        </label>
        <Button type="submit" disabled={savingRules}>
          {savingRules ? "Saving..." : "Save rules"}
        </Button>
      </form>
    );
  }

  function renderActivity() {
    return events.length ? (
      <ul style={{ listStyle: "none", padding: 0 }}>
        {events.map((ev) => (
          <li
            key={ev.id}
            style={{
              border: "1px solid #eee",
              borderRadius: 8,
              padding: 12,
              marginBottom: 8,
            }}
          >
            <div>
              <b>{ev.type}</b> • {new Date(ev.created_at).toLocaleString()}
            </div>
            <div style={{ fontSize: 12, color: "#555" }}>
              {ev.subject} — {ev.from}
            </div>

            {ev.type === "drafted" && ev.payload?.reply_subject && (
              <div style={{ marginTop: 6 }}>
                <div style={{ fontWeight: 600 }}>
                  {ev.payload.reply_subject}
                </div>
                <pre style={{ whiteSpace: "pre-wrap" }}>
                  {String(ev.payload?.reply_body || "").slice(0, 400)}
                </pre>
                <div style={{ fontSize: 12, color: "#777" }}>
                  source: {ev.payload?.source || "n/a"} • escalate:{" "}
                  {String(ev.payload?.escalate ?? false)}
                  {ev.payload?.error ? (
                    <div style={{ color: "crimson" }}>
                      error: {String(ev.payload.error)}
                    </div>
                  ) : null}
                </div>
              </div>
            )}

            {ev.type === "crm_synced" && (
              <div style={{ fontSize: 12, color: "green", marginTop: 6 }}>
                CRM synced (contact_id: {ev.payload?.contact_id || "n/a"})
              </div>
            )}

            {ev.type === "error" && (
              <pre style={{ color: "crimson" }}>
                {JSON.stringify(ev.payload, null, 2)}
              </pre>
            )}
          </li>
        ))}
      </ul>
    ) : (
      <p style={{ color: "#555" }}>No recent activity.</p>
    );
  }

  function renderAdmin() {
    if (session?.user.role !== "admin") return <p>Forbidden</p>;
    return (
      <div>
        <div style={{ display: "flex", gap: 8, marginBottom: 8 }}>
          <Button onClick={loadOutgoing} disabled={loadingOutgoing}>
            {loadingOutgoing ? "Loading..." : "Refresh"}
          </Button>
        </div>
        {outgoing.length ? (
          <ul style={{ listStyle: "none", padding: 0 }}>
            {outgoing.map((o) => (
              <li
                key={o.id}
                style={{
                  border: "1px solid #eee",
                  borderRadius: 8,
                  padding: 12,
                  marginBottom: 8,
                }}
              >
                <div style={{ fontWeight: 600 }}>{o.subject}</div>
                <div style={{ fontSize: 12, color: "#555" }}>
                  Sent: {new Date(o.sent_at).toLocaleString()}
                </div>
                <div style={{ marginTop: 6 }}>
                  <div>
                    <b>To:</b> {o.to || "—"}
                  </div>
                  <div>
                    <b>From:</b> {o.from || "—"}
                  </div>
                  <div>
                    <b>Sender (user):</b> {o.user?.email || "—"}
                  </div>
                </div>
                <div style={{ fontSize: 12, color: "#777", marginTop: 6 }}>
                  msg_id: {o.provider_msg_id || "—"} • thread:{" "}
                  {o.thread_id || "—"}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p style={{ color: "#555" }}>No outgoing emails yet.</p>
        )}
      </div>
    );
  }

  if (!session) return null;

  const tabs = [
    { key: "inbox", label: "Inbox" },
    { key: "rules", label: "AI Rules" },
    { key: "activity", label: "Activity" },
    ...(session?.user.role === "admin"
      ? [{ key: "admin", label: "Admin" }]
      : []),
    { key: "connections", label: "Connections" },
  ];

  return (
    <div>
      <p>
        <strong>User:</strong> {session.user.email} ({session.user.role})
      </p>
      <p>
        <strong>Company:</strong>{" "}
        {session.company
          ? `${session.company.name} (join_code: ${session.company.join_code})`
          : `ID ${session.user.company ?? "—"}`}
      </p>

      <Tabs tabs={tabs as any} active={activeTab} onChange={setActiveTab} />

      <div style={{ marginTop: 16 }}>
        {activeTab === "inbox" && renderInbox()}
        {activeTab === "rules" && renderRules()}
        {activeTab === "activity" && renderActivity()}
        {activeTab === "admin" && renderAdmin()}
        {activeTab === "connections" && renderConnections()}
      </div>

      <DraftModal
        open={draftOpen}
        emailId={draftEmailId}
        onClose={() => setDraftOpen(false)}
        onSent={async () => {
          await loadRulesEventsAndHubSpot();
          await loadOutgoing();
        }}
      />

      <Modal
        open={viewOpen}
        title={viewEmail?.subject || "Email"}
        onClose={() => setViewOpen(false)}
      >
        {viewEmail && (
          <div style={{ display: "grid", gap: 8 }}>
            <div>
              <b>From:</b> {viewEmail.from}
            </div>
            <div>
              <b>Received:</b>{" "}
              {new Date(viewEmail.received_at).toLocaleString()}
            </div>
            <pre style={{ whiteSpace: "pre-wrap" }}>{viewEmail.snippet}</pre>
          </div>
        )}
      </Modal>
    </div>
  );
}
