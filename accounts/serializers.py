import re

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User

USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,30}$")
ASSIGNABLE_ROLES = (User.Role.AUDITOR, User.Role.TECHNICIAN)


def validate_password_for(password, user=None):
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return password


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "role", "is_active", "date_joined", "last_login"]
        read_only_fields = fields


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


class UserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=30)
    role = serializers.ChoiceField(choices=ASSIGNABLE_ROLES)
    password = serializers.CharField(max_length=256, trim_whitespace=False, write_only=True)

    def validate_username(self, value):
        value = value.strip().lower()
        if not USERNAME_RE.match(value):
            raise serializers.ValidationError("Use 3–30 lowercase letters, digits, dots or underscores.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate(self, attrs):
        # Similarity check needs the username, so validate the password against a throwaway user.
        validate_password_for(attrs["password"], User(username=attrs["username"]))
        return attrs

    def create(self, validated):
        return User.objects.create_user(
            username=validated["username"], password=validated["password"], role=validated["role"]
        )


class UserUpdateSerializer(serializers.Serializer):
    """Admins change a role (auditor/technician) or remove/restore access."""

    role = serializers.ChoiceField(choices=ASSIGNABLE_ROLES, required=False)
    is_active = serializers.BooleanField(required=False)


class SetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=256, trim_whitespace=False)
