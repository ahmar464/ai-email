# backend/crm/hubspot_api.py
from typing import Optional, Tuple, Dict
from datetime import timedelta
from email.utils import parseaddr
import time
import requests
from django.conf import settings
from django.utils import timezone
from .models import HubspotCredentials
from accounts.models import Company

API_BASE = "https://api.hubapi.com"

def _ensure_fresh_token(creds: HubspotCredentials) -> None:
    if not creds.refresh_token_enc:
        return
    if creds.token_expires_at and creds.token_expires_at > timezone.now() + timedelta(seconds=30):
        return
    data = {
        "grant_type": "refresh_token",
        "client_id": settings.HS_CLIENT_ID,
        "client_secret": settings.HS_CLIENT_SECRET,
        "refresh_token": creds.refresh_token_enc,
    }
    r = requests.post("https://api.hubapi.com/oauth/v1/token", data=data, timeout=30)
    r.raise_for_status()
    tok = r.json()
    creds.access_token_enc = tok["access_token"]
    expires_in = int(tok.get("expires_in", 1800))
    creds.token_expires_at = timezone.now() + timedelta(seconds=max(60, expires_in - 60))
    creds.save(update_fields=["access_token_enc", "token_expires_at"])

class HubSpotClient:
    def __init__(self, creds: HubspotCredentials):
        self.creds = creds

    def _headers(self):
        _ensure_fresh_token(self.creds)
        return {"Authorization": f"Bearer {self.creds.access_token_enc}", "Content-Type": "application/json"}

    def _req(self, method: str, path: str, *, json=None, params=None):
        url = f"{API_BASE}{path}"
        r = requests.request(method, url, headers=self._headers(), json=json, params=params, timeout=30)
        if r.status_code == 401 and self.creds.refresh_token_enc:
            self.creds.token_expires_at = timezone.now()
            self.creds.save(update_fields=["token_expires_at"])
            r = requests.request(method, url, headers=self._headers(), json=json, params=params, timeout=30)
        r.raise_for_status()
        return r.json() if (r.text and r.text.strip()) else {}

    # Contacts (v3)
    def find_contact_by_email(self, email: str) -> Optional[str]:
        body = {
            "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}],
            "properties": ["email", "firstname", "lastname"],
            "limit": 1,
        }
        res = self._req("POST", "/crm/v3/objects/contacts/search", json=body)
        results = res.get("results", [])
        return str(results[0]["id"]) if results else None

    def create_contact(self, email: str, firstname: str = "", lastname: str = "") -> str:
        body = {"properties": {"email": email}}
        if firstname:
            body["properties"]["firstname"] = firstname
        if lastname:
            body["properties"]["lastname"] = lastname
        res = self._req("POST", "/crm/v3/objects/contacts", json=body)
        return str(res["id"])

    def ensure_contact(self, email: str, firstname: str = "", lastname: str = "") -> str:
        cid = self.find_contact_by_email(email)
        return cid or self.create_contact(email, firstname, lastname)

    def create_timeline_event_integrators(
        self, event_template_id: str, contact_id: str, tokens: Dict[str, str], *, happened_at_ms: Optional[int] = None
    ) -> Dict:
        payload = {
            "eventTemplateId": event_template_id,     
            "objectId": int(contact_id),              
            "tokens": tokens,
            "eventTimestamp": happened_at_ms or int(time.time() * 1000),
        }
        return self._req("POST", "/integrators/timeline/v3/events", json=payload)

def _split_name(display: str) -> Tuple[str, str]:
    name, email = parseaddr(display or "")
    return (name or "").strip(), (email or "").strip()

def get_company_hs_client(company: Company) -> Optional[HubSpotClient]:
    try:
        creds = company.hubspot
    except HubspotCredentials.DoesNotExist:
        return None
    if not creds or not creds.access_token_enc:
        return None
    return HubSpotClient(creds)

def sync_outbound_to_hubspot(company: Company, to_addr_display: str, subject: str, body: str, provider_msg_id: str) -> Optional[str]:
    cli = get_company_hs_client(company)
    if not cli:
        return None

    name, email = _split_name(to_addr_display)
    first, last = "", ""
    if name:
        parts = name.split()
        first, last = parts[0], (" ".join(parts[1:]) if len(parts) > 1 else "")

    contact_id = cli.ensure_contact(email=email, firstname=first, lastname=last)

    evt_id = getattr(settings, "HS_TIMELINE_EVENT_ID", "") or ""
    if evt_id:
        excerpt = (body or "").strip()
        if len(excerpt) > 8000:
            excerpt = excerpt[:8000] + "…"
        tokens = {
            "subject": subject or "(no subject)",
            "to_display": name or email,
            "provider_msg_id": provider_msg_id or "",
            "excerpt": excerpt,
        }
        try:
            cli.create_timeline_event_integrators(evt_id, contact_id, tokens)
        except Exception:
            pass
    return contact_id
