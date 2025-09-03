from django.contrib.auth import authenticate
from rest_framework import serializers
from .models import Company, User

class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "join_code", "created_at"]
        read_only_fields = ["id", "join_code", "created_at"]
        

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "role", "company", "created_at"]
        read_only_fields = ["id", "created_at"]

class RegisterCompanySerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=6)
    company_name = serializers.CharField(max_length=140)

    def create(self, validated):
        company = Company.objects.create(name=validated["company_name"])
        user = User.objects.create_user(
            email=validated["email"],
            password=validated["password"],
            company=company,
            role="admin",
            is_staff=True,
        )
        return {"company": company, "user": user}

class JoinCompanySerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=6)
    join_code = serializers.CharField(max_length=12)

    def create(self, validated):
        try:
            company = Company.objects.get(join_code=validated["join_code"])
        except Company.DoesNotExist:
            raise serializers.ValidationError({"join_code": "Invalid join code"})
        user = User.objects.create_user(
            email=validated["email"],
            password=validated["password"],
            company=company,
            role="member",
        )
        return {"company": company, "user": user}

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = authenticate(email=attrs["email"], password=attrs["password"])
        if not user:
            raise serializers.ValidationError("Invalid credentials")
        attrs["user"] = user
        return attrs
