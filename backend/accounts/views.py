from rest_framework import status
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import (
    RegisterCompanySerializer, JoinCompanySerializer, LoginSerializer,
    CompanySerializer, UserSerializer
)

def issue_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}

class RegisterCompanyView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        ser = RegisterCompanySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        out = ser.save()
        tokens = issue_tokens_for_user(out["user"])
        return Response({
            "company": CompanySerializer(out["company"]).data,
            "user": UserSerializer(out["user"]).data,
            "tokens": tokens
        }, status=status.HTTP_201_CREATED)

class JoinCompanyView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        ser = JoinCompanySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        out = ser.save()
        tokens = issue_tokens_for_user(out["user"])
        return Response({
            "company": CompanySerializer(out["company"]).data,
            "user": UserSerializer(out["user"]).data,
            "tokens": tokens
        }, status=status.HTTP_201_CREATED)

class LoginView(APIView):
    permission_classes = [AllowAny]
    
    def post(self, request):
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.validated_data["user"]
        tokens = issue_tokens_for_user(user)

        company_data = CompanySerializer(user.company).data if user.company_id else None

        return Response({
            "user": UserSerializer(user).data,
            "company": company_data,          
            "tokens": tokens
        })
