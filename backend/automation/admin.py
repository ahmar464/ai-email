from django.contrib import admin
from .models import EmailEvent,Email,AIRules,GmailAccount
# Register your models here.
admin.site.register(EmailEvent)
admin.site.register(Email)
admin.site.register(AIRules)
admin.site.register(GmailAccount)
