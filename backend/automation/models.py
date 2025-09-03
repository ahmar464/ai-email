from django.db import models
from django.conf import settings

class GmailAccount(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="gmail")
    google_user_id = models.TextField(unique=True)
    email = models.EmailField()
    access_token_enc = models.TextField()
    refresh_token_enc = models.TextField(null=True, blank=True)
    scope = models.TextField(null=True, blank=True)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    history_id = models.TextField(null=True, blank=True)
    connected_at = models.DateTimeField(auto_now_add=True)

class AIRules(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_rules")
    tone = models.TextField(null=True, blank=True)   
    style = models.TextField(null=True, blank=True)  
    auto_send = models.BooleanField(default=False)
    escalation_keywords = models.JSONField(default=list, blank=True)
    max_tokens = models.SmallIntegerField(default=600)
    updated_at = models.DateTimeField(auto_now=True)

class Email(models.Model):
    DIRECTION = (("in","in"), ("out","out"))
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="emails")
    provider_msg_id = models.TextField()
    thread_id = models.TextField(null=True, blank=True)
    direction = models.CharField(max_length=3, choices=DIRECTION)
    from_email = models.EmailField()
    to_emails = models.JSONField(default=list, blank=True)
    cc_emails = models.JSONField(default=list, blank=True)
    bcc_emails = models.JSONField(default=list, blank=True)
    subject = models.TextField(null=True, blank=True)
    snippet = models.TextField(null=True, blank=True)
    body = models.TextField(null=True, blank=True)
    headers = models.JSONField(default=dict, blank=True)
    attachments = models.JSONField(default=list, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user","provider_msg_id"], name="uniq_user_provider_msg")
        ]

class EmailEvent(models.Model):
    TYPES = (
        ("received","received"),
        ("classified","classified"),
        ("drafted","drafted"),
        ("sent","sent"),
        ("crm_synced","crm_synced"),
        ("error","error"),
    )
    email = models.ForeignKey(Email, on_delete=models.CASCADE, related_name="events")
    type = models.CharField(max_length=20, choices=TYPES)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
