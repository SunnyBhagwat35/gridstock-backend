from django.contrib.auth import authenticate
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import User
from .permissions import IsAdminRole
from .serializers import (
    LoginSerializer,
    SetPasswordSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
    validate_password_for,
)


class LoginThrottle(ScopedRateThrottle):
    scope = "login"

    def get_cache_key(self, request, view):  # throttle by client IP, signed in or not
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login(request):
    data = LoginSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    # ModelBackend returns None for inactive users, so removed accounts get the same generic error.
    user = authenticate(request, username=data.validated_data["username"], password=data.validated_data["password"])
    if user is None:
        return Response({"detail": "Invalid username or password."}, status=status.HTTP_400_BAD_REQUEST)
    token, _ = Token.objects.get_or_create(user=user)
    User.objects.filter(pk=user.pk).update(last_login=timezone.now())
    return Response({"token": token.key, "user": UserSerializer(user).data})


@api_view(["POST"])
def logout(request):
    # One token per user: signing out ends that user's sessions everywhere (documented trade-off).
    Token.objects.filter(user=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
def me(request):
    return Response(UserSerializer(request.user).data)


class UserListView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response(UserSerializer(User.objects.all(), many=True).data)

    def post(self, request):
        data = UserCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = data.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    permission_classes = [IsAdminRole]

    def patch(self, request, pk):
        data = UserUpdateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        changes = data.validated_data
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=pk).first()
            if user is None:
                return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
            if user.pk == request.user.pk:
                return Response({"detail": "You cannot change your own role or access."}, status=status.HTTP_400_BAD_REQUEST)
            if user.role == User.Role.ADMIN and "role" in changes:
                return Response({"detail": "Admin accounts keep the Admin role."}, status=status.HTTP_400_BAD_REQUEST)
            if (
                user.role == User.Role.ADMIN
                and changes.get("is_active") is False
                and not User.objects.filter(role=User.Role.ADMIN, is_active=True).exclude(pk=user.pk).exists()
            ):
                return Response({"detail": "At least one active admin must remain."}, status=status.HTTP_400_BAD_REQUEST)
            for field, value in changes.items():
                setattr(user, field, value)
            user.save(update_fields=list(changes.keys()) or None)
            if changes.get("is_active") is False:
                Token.objects.filter(user=user).delete()  # removed users are signed out at once
        return Response(UserSerializer(user).data)


class UserSetPasswordView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, pk):
        user = User.objects.filter(pk=pk).first()
        if user is None:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        data = SetPasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        password = validate_password_for(data.validated_data["password"], user)
        user.set_password(password)
        user.save(update_fields=["password"])
        if user.pk != request.user.pk:
            Token.objects.filter(user=user).delete()  # existing sessions end after a reset
        return Response(status=status.HTTP_204_NO_CONTENT)
