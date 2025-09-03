# backend/crm/views.py
import urllib.parse as urlparse
import requests
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from django.http import JsonResponse, HttpResponseRedirect, HttpResponseBadRequest
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired

from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.views import APIView
from rest_framework.response import Response

from .models import HubspotCredentials

signer = TimestampSigner()


def _scopes_str() -> str:
    return " ".join([
        "oauth",
        "crm.objects.contacts.write",
        "timeline",
        "crm.objects.contacts.read",
    ])
# def _scopes_str() -> str:
#     return " ".join([
#         "crm.objects.contacts.read",
#         "crm.objects.contacts.write",
#         "crm.schemas.contacts.read",
#         "crm.schemas.contacts.write",
#         "oauth",
#     ])



class HubSpotStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        company = request.user.company
        if not company:
            return Response({"connected": False, "reason": "no_company"}, status=200)
        creds = getattr(company, "hubspot", None)
        if not creds or not creds.access_token_enc:
            return Response({"connected": False}, status=200)
        return Response({
            "connected": True,
            "auth_type": creds.auth_type,
            "expires_at": creds.token_expires_at,
        })

class HubSpotOAuthStartView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        client_id = getattr(settings, "HS_CLIENT_ID", "")
        redirect_uri = getattr(settings, "HS_REDIRECT_URI", "")
        if not client_id or not redirect_uri:
            return HttpResponseBadRequest("HubSpot OAuth not configured")

        state = signer.sign(str(request.user.id))
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": _scopes_str(),
        }
        auth_url = f"https://app.hubspot.com/oauth/authorize?{urlparse.urlencode(params)}&state={state}"
        return JsonResponse({"auth_url": auth_url})

class HubSpotOAuthCallbackView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        code = request.GET.get("code")
        state = request.GET.get("state")
        if not code or not state:
            return HttpResponseBadRequest("Missing code/state")

        try:
            user_id = int(signer.unsign(state, max_age=600))
        except (BadSignature, SignatureExpired):
            return HttpResponseBadRequest("Invalid or expired state")

        client_id = getattr(settings, "HS_CLIENT_ID", "")
        client_secret = getattr(settings, "HS_CLIENT_SECRET", "")
        redirect_uri = getattr(settings, "HS_REDIRECT_URI", "")
        if not (client_id and client_secret and redirect_uri):
            return HttpResponseBadRequest("HubSpot OAuth not configured")

        data = {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "code": code,
        }
        r = requests.post("https://api.hubapi.com/oauth/v1/token", data=data, timeout=30)
        try:
            r.raise_for_status()
        except Exception:
            return HttpResponseBadRequest(f"Token exchange failed: {r.text}")

        tok = r.json()
        access = tok.get("access_token")
        refresh = tok.get("refresh_token")
        expires_in = int(tok.get("expires_in", 1800))
        expires_at = timezone.now() + timedelta(seconds=max(60, expires_in - 60))

        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.filter(id=user_id).first()
        if not user or not user.company_id:
            return HttpResponseBadRequest("User or company not found")

        creds, _ = HubspotCredentials.objects.get_or_create(company=user.company)
        creds.auth_type = "oauth"
        creds.access_token_enc = access
        if refresh:
            creds.refresh_token_enc = refresh
        creds.token_expires_at = expires_at
        creds.save()

        front = getattr(settings, "FRONTEND_BASE", "http://localhost:3000")
        return HttpResponseRedirect(f"{front}/dashboard?hubspot=connected")

