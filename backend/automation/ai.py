import json
import re
from typing import Dict, Any

from django.conf import settings
from openai import OpenAI
from .models import AIRules, Email

def _client() -> OpenAI | None:
    key = getattr(settings, "OPENAI_API_KEY", None)
    if not key:
        return None
    return OpenAI(api_key=key)

def _rules_for(user) -> AIRules:
    rules, _ = AIRules.objects.get_or_create(user=user)
    if rules.tone is None: rules.tone = "polite"
    if rules.style is None: rules.style = "concise"
    rules.save()
    return rules

PROMPT = """You are an email assistant. Draft a professional reply in English that addresses the sender's intent.

Return STRICT JSON:
{
  "summary": "<one short paragraph summarizing the inbound email>",
  "reply_subject": "<subject that preserves 'Re:' when appropriate>",
  "reply_body": "<plain-text reply that answers the request and proposes clear next steps>",
  "escalate": true|false
}

Rules:
- DO NOT copy sentences from the inbound email. Paraphrase; quote at most a few words if necessary.
- Keep the reply actionable (e.g., propose times, request files, give next steps).
- Tone & style should follow the provided preferences.
- Plain text only (no HTML). Keep it brief unless 'style' says 'detailed'.
- Set "escalate": true if the content looks sensitive (angry/legal/security/billing/cancellation) or risky to auto-send.
"""

def _json_from_text(txt: str) -> Dict[str, Any]:
    try:
        return json.loads(txt)
    except Exception:
        pass
    m = re.search(r"\{.*\}", txt, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return {"summary": "", "reply_subject": "", "reply_body": txt, "escalate": False}
    return {"summary": "", "reply_subject": "", "reply_body": txt, "escalate": False}

def _draft_via_responses(cli: OpenAI, model: str, payload: str, max_tokens: int) -> Dict[str, Any]:
    res = cli.responses.create(
        model=model,
        instructions=PROMPT,
        response_format={"type": "json_object"},
        temperature=0.3,
        max_output_tokens=max_tokens,  # works for newer SDKs; ignored by older
        input=[{"role": "user", "content": payload}],
    )
    out = res.output_text or ""
    data = _json_from_text(out)
    data["_source_impl"] = "responses"
    return data

def _draft_via_chat(cli: OpenAI, model: str, payload: str, max_tokens: int) -> Dict[str, Any]:
    # Fallback for older SDKs: classic chat.completions
    # Many newer models accept response_format={"type":"json_object"}; if it errors, we still parse best-effort.
    try:
        cc = cli.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": payload},
            ],
            temperature=0.3,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
    except Exception:
        cc = cli.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": payload},
            ],
            temperature=0.3,
            max_tokens=max_tokens,
        )
    out = cc.choices[0].message.content or ""
    data = _json_from_text(out)
    data["_source_impl"] = "chat.completions"
    return data

def generate_summary_and_draft(email: Email, rules: AIRules) -> Dict[str, Any]:
    original = (email.body or email.snippet or "").strip()
    model = getattr(settings, "OPENAI_MODEL", "gpt-4o-mini")
    cli = _client()

    # No key -> safe fallback (not auto-send)
    if not cli:
        subj = f"Re: {email.subject}" if email.subject else "Re: Your email"
        rb = (
            "Hello,\n\nThanks for your message. Based on your note, here are suggested next steps:\n"
            "- Please confirm your goal and any deadline.\n"
            "- Share any files or specifics needed.\n\n"
            "Best regards,\n— AI Email Assistant"
        )
        return {
            "summary": original[:400],
            "reply_subject": subj,
            "reply_body": rb,
            "escalate": True,     # be conservative without model
            "source": "fallback:no_api_key",
        }

    payload = (
        f"Tone: {rules.tone}\n"
        f"Style: {rules.style}\n"
        f"Subject: {email.subject or '(no subject)'}\n"
        f"From: {email.from_email}\n"
        f"Body:\n{original}\n"
        f"Escalation keywords: {', '.join(rules.escalation_keywords or [])}\n"
        f"Max tokens: {rules.max_tokens}\n"
    )

    # Try Responses API, then fallback to Chat Completions
    try:
        data = _draft_via_responses(cli, model, payload, rules.max_tokens)
    except Exception as e1:
        try:
            data = _draft_via_chat(cli, model, payload, rules.max_tokens)
        except Exception as e2:
            subj = f"Re: {email.subject}" if email.subject else "Re: Your email"
            rb = (
                "Hello,\n\nThanks for your message. I’ll review and follow up shortly with next steps.\n\n"
                "Best regards,\n— AI Email Assistant"
            )
            return {
                "summary": original[:400],
                "reply_subject": subj,
                "reply_body": rb,
                "escalate": True,
                "source": f"error:{type(e1).__name__}/{type(e2).__name__}",
                "error": str(e2)[:300],
            }

    subj = data.get("reply_subject") or (f"Re: {email.subject}" if email.subject else "Re: Your email")
    body = data.get("reply_body") or "Hello,\n\nThanks for your email. I will revert with details.\n\nBest regards,\n— AI Email Assistant"
    summ = data.get("summary") or original[:200]
    esc  = bool(data.get("escalate", False))
    src  = "openai:" + data.get("_source_impl", "unknown")

    return {"summary": summ, "reply_subject": subj, "reply_body": body, "escalate": esc, "source": src}
