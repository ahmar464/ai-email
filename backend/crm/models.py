from django.db import models

# Create your models here.

class HubspotCredentials(models.Model):
    AUTH_TYPES = (("api_key","api_key"), ("oauth","oauth"))
    company = models.OneToOneField("accounts.Company", on_delete=models.CASCADE, related_name="hubspot")
    auth_type = models.CharField(max_length=16, choices=AUTH_TYPES, default="api_key")
    api_key_enc = models.TextField(null=True, blank=True)
    access_token_enc = models.TextField(null=True, blank=True)
    refresh_token_enc = models.TextField(null=True, blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    connected_at = models.DateTimeField(auto_now_add=True)
