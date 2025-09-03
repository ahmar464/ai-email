"use client";
import { useEffect, useState } from "react";
import Modal from "./ui/Modal";
import Button from "./Button";
import { aiApi, gmailApi } from "@/lib/api";
import type { DraftResponse } from "@/lib/types";

export default function DraftModal({
  open,
  emailId,
  onClose,
  onSent,
}: {
  open: boolean;
  emailId: number | null;
  onClose: () => void;
  onSent?: (messageId: string) => void;
}) {
  const [loading, setLoading] = useState(false);
  const [draft, setDraft] = useState<DraftResponse | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");

  useEffect(() => {
    if (!open || !emailId) return;
    setLoading(true);
    (async () => {
      try {
        const d = await aiApi.draft(emailId);
        setDraft(d);
        setSubject(d.draft_subject);
        setBody(d.draft_body);
      } catch (e) {
        alert("Failed to draft");
        onClose();
      } finally {
        setLoading(false);
      }
    })();
  }, [open, emailId, onClose]);

  async function send() {
    if (!emailId) return;
    try {
      const res = await gmailApi.reply(emailId, subject, body);
      onSent?.(res.message_id);
      onClose();
    } catch (e: any) {
      alert(e.message || "Failed to send");
    }
  }

  return (
    <Modal
      open={open}
      title="Draft reply"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Close</Button>
          <Button onClick={send} disabled={loading || !subject || !body}>
            Send
          </Button>
        </>
      }
    >
      {loading ? (
        <div>Generating draft…</div>
      ) : (
        <div style={{ display: "grid", gap: 8 }}>
          <label>
            Subject
            <br />
            <input
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-[500px]"
            />
          </label>
          <label>
            Body
            <br />
            <textarea
              rows={10}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="w-[600px]"
            />
          </label>
          {draft?.escalate && (
            <div style={{ color: "gold" }}>
              ⚠️ Escalation keyword detected. Auto-send disabled; please review
              before sending.
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}
