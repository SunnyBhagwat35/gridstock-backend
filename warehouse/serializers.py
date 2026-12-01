import re

from rest_framework import serializers

from .models import Movement, Pallet, Shuttle

PALLET_RE = re.compile(r"^[A-Z0-9-]{3,20}$")
BARCODE_RE = re.compile(r"^\d{8,14}$")
LOCATION_RE = re.compile(r"^[A-E][1-5]$")


class PalletSerializer(serializers.ModelSerializer):
    location = serializers.CharField(source="location.code")
    loaded_by = serializers.SerializerMethodField()
    unloaded_by = serializers.SerializerMethodField()

    class Meta:
        model = Pallet
        fields = ["id", "pallet_number", "barcode", "product_name", "quantity", "location", "status",
                  "loaded_at", "loaded_by", "unloaded_at", "unloaded_by"]

    def get_loaded_by(self, obj):
        return obj.loaded_by.username if obj.loaded_by else None

    def get_unloaded_by(self, obj):
        return obj.unloaded_by.username if obj.unloaded_by else None


class LoadSerializer(serializers.Serializer):
    pallet_number = serializers.CharField(max_length=40)
    barcode = serializers.CharField(max_length=40)
    product_name = serializers.CharField(max_length=200)
    quantity = serializers.IntegerField(min_value=1, max_value=10000, error_messages={
        "min_value": "Use a whole number from 1 to 10,000.", "max_value": "Use a whole number from 1 to 10,000.",
        "invalid": "Use a whole number from 1 to 10,000."})
    location = serializers.CharField(max_length=4)

    def validate_pallet_number(self, v):
        v = v.strip().upper()
        if not PALLET_RE.match(v):
            raise serializers.ValidationError("Use 3–20 letters, digits or dashes.")
        return v

    def validate_barcode(self, v):
        v = v.strip()
        if not BARCODE_RE.match(v):
            raise serializers.ValidationError("Barcode must be 8–14 digits.")
        return v

    def validate_product_name(self, v):
        v = " ".join(v.split())
        if not v:
            raise serializers.ValidationError("Enter the item or product name.")
        if len(v) > 80:
            raise serializers.ValidationError("Keep the name under 80 characters.")
        return v

    def validate_location(self, v):
        v = v.strip().upper()
        if not LOCATION_RE.match(v):
            raise serializers.ValidationError("Unknown location.")
        if v == "A1":
            raise serializers.ValidationError("A1 is the transfer point and cannot store pallets.")
        return v


class UnloadSerializer(serializers.Serializer):
    location = serializers.CharField(max_length=4)
    # Optional guard: the pallet the user saw. A mismatch means their map was stale.
    pallet_number = serializers.CharField(max_length=40, required=False, allow_blank=True)

    def validate_location(self, v):
        v = v.strip().upper()
        if not LOCATION_RE.match(v):
            raise serializers.ValidationError("Unknown location.")
        return v


class MovementSerializer(serializers.ModelSerializer):
    pallet_number = serializers.CharField(source="pallet.pallet_number")
    product_name = serializers.CharField(source="pallet.product_name")
    location = serializers.CharField(source="location.code")

    class Meta:
        model = Movement
        fields = ["id", "action", "pallet_number", "product_name", "location", "username", "created_at"]


class ShuttleSerializer(serializers.ModelSerializer):
    position = serializers.CharField(source="position.code", allow_null=True)
    status_label = serializers.CharField(source="get_status_display")

    class Meta:
        model = Shuttle
        fields = ["code", "name", "status", "status_label", "battery_percent", "position", "updated_at"]
