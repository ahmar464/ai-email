# backend/automation/views.py
from datetime import datetime, timedelta
from django.conf import settings
from django.http import JsonResponse, HttpResponseRedirect, HttpResponseBadRequest
from django.utils import timezone
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired

from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from .google_oauth import (
    build_auth_url,
    exchange_code_for_tokens,
    get_userinfo,
    get_gmail_profile,
)
from .models import GmailAccount, Email, EmailEvent, AIRules
from .gmail_api import list_message_ids, get_message_raw, parse_message, reply_to_email
from .ai import generate_summary_and_draft, _rules_for

from crm.hubspot_api import sync_outbound_to_hubspot

signer = TimestampSigner()


def _ms_to_aware_utc(ms: int | str | None):
    if not ms:
        return None
    try:
        ms_i = int(ms)
        dt = datetime.utcfromtimestamp(ms_i / 1000.0)
        return timezone.make_aware(dt, timezone.utc)
    except Exception:
        return None


class GoogleOAuthStartView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_REDIRECT_URI:
            return HttpResponseBadRequest("Google OAuth not configured")
        state = signer.sign(str(request.user.id))
        auth_url = build_auth_url(settings.GOOGLE_CLIENT_ID, settings.GOOGLE_REDIRECT_URI, state)
        return JsonResponse({"auth_url": auth_url})


class GoogleOAuthCallbackView(APIView):
    permission_classes = [AllowAny]  # Google redirects back here (no JWT)

    def get(self, request):
        code = request.GET.get("code")
        state = request.GET.get("state")
        if not code or not state:
            return HttpResponseBadRequest("Missing code/state")

        try:
            user_id = int(signer.unsign(state, max_age=600))
        except (BadSignature, SignatureExpired):
            return HttpResponseBadRequest("Invalid or expired state")

        token_data = exchange_code_for_tokens(
            code=code,
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET,
            redirect_uri=settings.GOOGLE_REDIRECT_URI,
        )
        access = token_data.get("access_token")
        refresh = token_data.get("refresh_token")
        scope = token_data.get("scope", "")
        expires_in = int(token_data.get("expires_in", 3600))
        expires_at = timezone.now() + timedelta(seconds=max(60, expires_in - 60))

        info = get_userinfo(access)
        google_sub = info.get("sub")
        primary_email = info.get("email")

        profile = get_gmail_profile(access)
        history_id = str(profile.get("historyId", ""))

        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.filter(id=user_id).first()
        if not user:
            return HttpResponseBadRequest("User not found")

        acct, created = GmailAccount.objects.get_or_create(
            user=user,
            defaults={
                "google_user_id": google_sub or "",
                "email": primary_email or "",
                "access_token_enc": access,
                "refresh_token_enc": refresh or "",
                "scope": scope,
                "token_expires_at": expires_at,
                "history_id": history_id,
            },
        )
        if not created:
            acct.google_user_id = google_sub or acct.google_user_id
            acct.email = primary_email or acct.email
            acct.access_token_enc = access
            if refresh:
                acct.refresh_token_enc = refresh
            acct.scope = scope
            acct.token_expires_at = expires_at
            acct.history_id = history_id or acct.history_id
            acct.save()

        front = getattr(settings, "FRONTEND_BASE", "http://localhost:3000")
        return HttpResponseRedirect(f"{front}/dashboard?google=connected")


class GmailImportRecentView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):

        max_count = int(request.data.get("max", 5))
        query = request.data.get("query") or "in:inbox newer_than:7d"

        try:
            acct = GmailAccount.objects.get(user=request.user)
        except GmailAccount.DoesNotExist:
            return Response({"detail": "No Gmail account connected"}, status=400)

        ids = list_message_ids(acct, query, max_results=max_count)

        saved = skipped = drafted = sent = 0
        out = []

        for mid in ids:
            raw = get_message_raw(acct, mid)
            parsed = parse_message(raw)

            provider_msg_id = raw.get("id")
            thread_id = parsed["thread_id"]
            received_at = _ms_to_aware_utc(parsed.get("internal_date"))

            email, created = Email.objects.get_or_create(
                user=request.user,
                provider_msg_id=provider_msg_id,
                defaults={
                    "company": request.user.company,
                    "thread_id": thread_id,
                    "direction": "in",
                    "from_email": parsed["from_email"],
                    "to_emails": parsed["to_emails"],
                    "cc_emails": parsed["cc_emails"],
                    "bcc_emails": parsed["bcc_emails"],
                    "subject": parsed["subject"],
                    "snippet": parsed["snippet"],
                    "body": parsed["body"],
                    "headers": parsed["headers"],
                    "received_at": received_at,
                },
            )

            if created:
                EmailEvent.objects.create(email=email, type="received", payload={"query": query})
                saved += 1

                # Draft via AI
                rules = _rules_for(request.user)
                draft = generate_summary_and_draft(email, rules)
                EmailEvent.objects.create(email=email, type="drafted", payload=draft)
                drafted += 1

                # Auto-send if allowed and not escalated
                if rules.auto_send and not draft.get("escalate", False):
                    try:
                        subj = draft["reply_subject"]
                        body = draft["reply_body"]
                        res = reply_to_email(acct, email, subj, body)

                        # Record outgoing copy
                        Email.objects.create(
                            company=request.user.company,
                            user=request.user,
                            provider_msg_id=res.get("id"),
                            thread_id=res.get("threadId") or email.thread_id,
                            direction="out",
                            from_email=acct.email,
                            to_emails=[email.from_email],
                            subject=subj,
                            snippet=body[:200],
                            body=body,
                            headers={},
                            sent_at=timezone.now(),
                        )
                        EmailEvent.objects.create(email=email, type="sent", payload={"message_id": res.get("id")})
                        sent += 1

                        # CRM sync (HubSpot)
                        try:
                            contact_id = sync_outbound_to_hubspot(
                                request.user.company,
                                to_addr_display=email.from_email,
                                subject=subj,
                                body=body,
                                provider_msg_id=res.get("id") or "",
                            )
                            EmailEvent.objects.create(email=email, type="crm_synced", payload={"contact_id": contact_id})
                        except Exception as ce:
                            EmailEvent.objects.create(email=email, type="error", payload={"crm_sync_error": str(ce)})

                    except Exception as se:
                        EmailEvent.objects.create(email=email, type="error", payload={"send_error": str(se)})

            else:
                skipped += 1

            out.append({
                "email_id": email.id,
                "provider_msg_id": provider_msg_id,
                "subject": email.subject,
                "from": email.from_email,
                "created": created,
            })

        return Response({"saved": saved, "skipped": skipped, "drafted": drafted, "sent": sent, "items": out})


class ListRecentEmailsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        limit = int(request.GET.get("limit", 5))
        qs = (
            Email.objects
            .filter(user=request.user, direction="in")
            .order_by("-received_at", "-created_at")[:limit]
        )
        items = []
        for e in qs:
            items.append({
                "id": e.id,
                "subject": e.subject or "(no subject)",
                "from": e.from_email,
                "snippet": e.snippet or "",
                "received_at": (e.received_at or e.created_at).isoformat(),
            })
        return Response({"items": items})


class AIDraftView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, email_id: int):
        try:
            email = Email.objects.get(id=email_id, user=request.user)
        except Email.DoesNotExist:
            return Response({"detail": "Email not found"}, status=404)

        rules = _rules_for(request.user)
        draft = generate_summary_and_draft(email, rules)
        EmailEvent.objects.create(email=email, type="drafted", payload=draft)

        return Response({
            "draft_subject": draft["reply_subject"],
            "draft_body": draft["reply_body"],
            "escalate": draft.get("escalate", False),
            "source": draft.get("source", "unknown"),
        })


class AIRulesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rules, _ = AIRules.objects.get_or_create(user=request.user)
        return Response({
            "tone": rules.tone or "polite",
            "style": rules.style or "concise",
            "auto_send": rules.auto_send,
            "escalation_keywords": rules.escalation_keywords or [],
            "max_tokens": rules.max_tokens,
        })

    def put(self, request):
        rules, _ = AIRules.objects.get_or_create(user=request.user)
        data = request.data or {}
        if "tone" in data:
            rules.tone = (data.get("tone") or "").strip() or None
        if "style" in data:
            rules.style = (data.get("style") or "").strip() or None
        if "auto_send" in data:
            rules.auto_send = bool(data.get("auto_send"))
        if "escalation_keywords" in data:
            val = data.get("escalation_keywords")
            if isinstance(val, str):
                val = [s.strip() for s in val.split(",") if s.strip()]
            rules.escalation_keywords = val or []
        if "max_tokens" in data:
            try:
                rules.max_tokens = int(data.get("max_tokens") or 600)
            except Exception:
                pass
        rules.save()
        return Response({"ok": True})


class RecentEventsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        limit = int(request.GET.get("limit", 20))
        evs = (
            EmailEvent.objects
            .filter(email__user=request.user)
            .select_related("email")
            .order_by("-created_at")[:limit]
        )
        items = []
        for ev in evs:
            items.append({
                "id": ev.id,
                "type": ev.type,
                "created_at": ev.created_at.isoformat(),
                "subject": ev.email.subject or "(no subject)",
                "from": ev.email.from_email,
                "payload": ev.payload or {},
            })
        return Response({"items": items})


class GmailSendReplyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, email_id: int):
        """
        Manually send a reply for an existing email.
        Body (optional): { "subject": "...", "body": "..." }
        If not provided, generates a fresh draft via OpenAI first.
        """
        try:
            email = Email.objects.get(id=email_id, user=request.user)
        except Email.DoesNotExist:
            return Response({"detail": "Email not found"}, status=404)

        try:
            acct = GmailAccount.objects.get(user=request.user)
        except GmailAccount.DoesNotExist:
            return Response({"detail": "No Gmail account connected"}, status=400)

        subj = (request.data or {}).get("subject")
        body = (request.data or {}).get("body")

        if not subj or not body:
            rules = _rules_for(request.user)
            draft = generate_summary_and_draft(email, rules)
            subj = subj or draft["reply_subject"]
            body = body or draft["reply_body"]
            EmailEvent.objects.create(email=email, type="drafted", payload=draft)

        try:
            res = reply_to_email(acct, email, subj, body)

            Email.objects.create(
                company=request.user.company,
                user=request.user,
                provider_msg_id=res.get("id"),
                thread_id=res.get("threadId") or email.thread_id,
                direction="out",
                from_email=acct.email,
                to_emails=[email.from_email],
                subject=subj,
                snippet=body[:200],
                body=body,
                headers={},
                sent_at=timezone.now(),
            )
            EmailEvent.objects.create(email=email, type="sent", payload={"message_id": res.get("id")})

            # CRM sync
            try:
                contact_id = sync_outbound_to_hubspot(
                    request.user.company,
                    to_addr_display=email.from_email,
                    subject=subj,
                    body=body,
                    provider_msg_id=res.get("id") or "",
                )
                EmailEvent.objects.create(email=email, type="crm_synced", payload={"contact_id": contact_id})
            except Exception as ce:
                EmailEvent.objects.create(email=email, type="error", payload={"crm_sync_error": str(ce)})

            return Response({"ok": True, "message_id": res.get("id")}, status=201)

        except Exception as e:
            EmailEvent.objects.create(email=email, type="error", payload={"error": str(e)})
            return Response({"detail": str(e)}, status=500)

class AdminOutgoingEmailsView(APIView):
    """
    Admin-only: list recent outgoing emails for this company.
    GET /api/admin/outgoing/?limit=50
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Guard: admin only
        if getattr(request.user, "role", "") != "admin":
            return Response({"detail": "Forbidden"}, status=403)

        limit = 50
        try:
            limit = max(1, min(200, int(request.GET.get("limit", 50))))
        except Exception:
            pass

        qs = (
            Email.objects
            .filter(company=request.user.company, direction="out")
            .select_related("user")
            .order_by("-sent_at", "-created_at")[:limit]
        )

        items = []
        for e in qs:
            items.append({
                "id": e.id,
                "subject": e.subject or "(no subject)",
                "to": ", ".join(e.to_emails or []),
                "from": e.from_email or "",
                "user": {
                    "id": e.user_id,
                    "email": getattr(e.user, "email", ""),
                },
                "sent_at": (e.sent_at or e.created_at).isoformat(),
                "provider_msg_id": e.provider_msg_id,
                "thread_id": e.thread_id,
            })
        return Response({"items": items})
