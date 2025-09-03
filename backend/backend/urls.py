"""
URL configuration for backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
# backend/urls.py
from django.contrib import admin
from django.urls import path
from accounts.views import RegisterCompanyView, JoinCompanyView, LoginView
from rest_framework_simplejwt.views import TokenRefreshView
from automation.views import GoogleOAuthStartView, GoogleOAuthCallbackView, GmailImportRecentView, ListRecentEmailsView, AIDraftView, AIRulesView,RecentEventsView,GmailSendReplyView, AdminOutgoingEmailsView
from crm.views import HubSpotStatusView, HubSpotOAuthStartView, HubSpotOAuthCallbackView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/register-company/', RegisterCompanyView.as_view()),
    path('api/auth/join-company/', JoinCompanyView.as_view()),
    path('api/auth/login/', LoginView.as_view()),
    path('api/auth/refresh/', TokenRefreshView.as_view()),
    
    path('api/oauth/google/start/', GoogleOAuthStartView.as_view()),                      
    path('api/auth/oauth/complete/google-oauth2/', GoogleOAuthCallbackView.as_view()),
    
    path('api/gmail/import-recent/', GmailImportRecentView.as_view()),
    path('api/emails/recent/', ListRecentEmailsView.as_view()),
    
    path('api/ai/draft/<int:email_id>/', AIDraftView.as_view()),
    path('api/ai/rules/', AIRulesView.as_view()),
    path('api/events/recent/', RecentEventsView.as_view()),
    path('api/gmail/reply/<int:email_id>/', GmailSendReplyView.as_view()),
    path("api/admin/outgoing/", AdminOutgoingEmailsView.as_view()),
    
    path("api/hubspot/status/", HubSpotStatusView.as_view()),
    path("api/hubspot/oauth/start/", HubSpotOAuthStartView.as_view()),
    path("api/hubspot/oauth/callback/", HubSpotOAuthCallbackView.as_view()),
]
