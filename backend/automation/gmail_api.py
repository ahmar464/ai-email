import base64
from typing import Any, Dict, List, Optional, Tuple
from datetime import timedelta

import requests
from email.message import EmailMessage
from email.utils import parseaddr

from django.conf import settings
from django.utils import timezone

from .models import GmailAccount

GMAIL_API = "https://gmail.googleapis.com/gmail/v1"


# -------- Token handling & low-level requests --------

def _refresh_access_token(acct: GmailAccount) -> None:
    if not acct.refresh_token_enc:
        return  # nothing we can do (user didn’t grant offline token)
    if acct.token_expires_at and acct.token_expires_at > timezone.now() + timedelta(seconds=30):
        return  # still valid

    data = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "refresh_token": acct.refresh_token_enc,
        "grant_type": "refresh_token",
    }
    r = requests.post("https://oauth2.googleapis.com/token", data=data, timeout=30)
    r.raise_for_status()
    tok = r.json()
    acct.access_token_enc = tok["access_token"]
    expires_in = int(tok.get("expires_in", 3600))
    acct.token_expires_at = timezone.now() + timedelta(seconds=max(60, expires_in - 60))
    acct.save(update_fields=["access_token_enc", "token_expires_at"])


def _gmail_request(acct: GmailAccount, method: str, path: str, params=None) -> Dict[str, Any]:
    _refresh_access_token(acct)
    headers = {"Authorization": f"Bearer {acct.access_token_enc}"}
    url = f"{GMAIL_API}{path}"
    r = requests.request(method, url, headers=headers, params=params, timeout=30)
    if r.status_code == 401:
        # try once more after refresh
        acct.token_expires_at = timezone.now()  # force refresh
        _refresh_access_token(acct)
        headers = {"Authorization": f"Bearer {acct.access_token_enc}"}
        r = requests.request(method, url, headers=headers, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def _gmail_post(acct: GmailAccount, path: str, json_body: dict) -> Dict[str, Any]:
    _refresh_access_token(acct)
    headers = {"Authorization": f"Bearer {acct.access_token_enc}", "Content-Type": "application/json"}
    url = f"{GMAIL_API}{path}"
    r = requests.post(url, headers=headers, json=json_body, timeout=30)
    if r.status_code == 401:
        acct.token_expires_at = timezone.now()
        _refresh_access_token(acct)
        headers["Authorization"] = f"Bearer {acct.access_token_enc}"
        r = requests.post(url, headers=headers, json=json_body, timeout=30)
    r.raise_for_status()
    return r.json()




def list_message_ids(acct: GmailAccount, q: str, max_results: int = 5) -> List[str]:
    res = _gmail_request(acct, "GET", "/users/me/messages", params={"q": q, "maxResults": max_results})
    return [m["id"] for m in res.get("messages", [])]


def get_message_raw(acct: GmailAccount, msg_id: str) -> Dict[str, Any]:
    return _gmail_request(acct, "GET", f"/users/me/messages/{msg_id}", params={"format": "full"})


def send_message_raw(acct: GmailAccount, raw_b64url: str, thread_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Send RFC-2822 message encoded as base64url in 'raw'.
    If thread_id is provided, Gmail will keep it threaded.
    """
    body = {"raw": raw_b64url}
    if thread_id:
        body["threadId"] = thread_id
    return _gmail_post(acct, "/users/me/messages/send", body)


def reply_to_email(acct: GmailAccount, email_obj, subject: str, body_text: str) -> Dict[str, Any]:
    """
    Compose a threaded reply to the inbound Email row.
    Sets Subject and threading headers; passes threadId.
    """
    # to: original sender
    to_addr = parseaddr(email_obj.from_email)[1] or email_obj.from_email
    # message-id header if available
    msg_id_hdr = (email_obj.headers or {}).get("Message-ID") or (email_obj.headers or {}).get("Message-Id")

    msg = EmailMessage()
    msg["To"] = to_addr
    msg["From"] = getattr(acct, "email", "")
    msg["Subject"] = subject
    if msg_id_hdr:
        msg["In-Reply-To"] = msg_id_hdr
        refs = (email_obj.headers or {}).get("References")
        msg["References"] = (refs + " " + msg_id_hdr) if refs else msg_id_hdr
    msg.set_content(body_text)

    raw_b64url = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    return send_message_raw(acct, raw_b64url, thread_id=email_obj.thread_id or None)


# -------- MIME helpers & parser --------

def _decode_part(data_b64: Optional[str]) -> str:
    if not data_b64:
        return ""
    try:
        return base64.urlsafe_b64decode(data_b64.encode("utf-8")).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _extract_headers(payload: Dict[str, Any]) -> Dict[str, str]:
    headers = {}
    for h in payload.get("headers", []):
        name = h.get("name")
        value = h.get("value", "")
        if name:
            headers[name] = value
    return headers


def _walk_parts(part: Dict[str, Any]) -> Tuple[str, str]:
    """
    Returns (text_plain, text_html) accumulated from a part tree.
    """
    mime = (part.get("mimeType") or "").lower()
    body_data = part.get("body", {}).get("data")
    text_plain, text_html = "", ""

    if mime == "text/plain":
        text_plain += _decode_part(body_data)
    elif mime == "text/html":
        text_html += _decode_part(body_data)

    for child in part.get("parts", []) or []:
        p, h = _walk_parts(child)
        text_plain += p
        text_html += h

    return text_plain, text_html


def parse_message(gmail_msg: Dict[str, Any]) -> Dict[str, Any]:
    payload = gmail_msg.get("payload", {}) or {}
    headers = _extract_headers(payload)

    subject = headers.get("Subject", "")
    from_email = headers.get("From", "")
    to_email = headers.get("To", "")
    cc = headers.get("Cc", "")
    bcc = headers.get("Bcc", "")
    snippet = gmail_msg.get("snippet", "") or ""

    # body
    text_plain, text_html = "", ""
    if payload.get("body", {}).get("data"):
        # single-part
        if (payload.get("mimeType") or "").lower() == "text/html":
            text_html = _decode_part(payload["body"]["data"])
        else:
            text_plain = _decode_part(payload["body"]["data"])
    else:
        # multi-part
        p, h = _walk_parts(payload)
        text_plain, text_html = p, h

    # choose best body
    body = text_plain or text_html or ""

    return {
        "message_id": headers.get("Message-Id", ""),
        "thread_id": gmail_msg.get("threadId", ""),
        "from_email": from_email,
        "to_emails": [e.strip() for e in to_email.split(",")] if to_email else [],
        "cc_emails": [e.strip() for e in cc.split(",")] if cc else [],
        "bcc_emails": [e.strip() for e in bcc.split(",")] if bcc else [],
        "subject": subject,
        "snippet": snippet,
        "headers": headers,
        "body": body,
        "internal_date": gmail_msg.get("internalDate"),  # ms since epoch (string)
    }
