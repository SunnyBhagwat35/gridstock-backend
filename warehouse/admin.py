from django.contrib import admin

from .models import Location, Movement, Pallet, Shuttle


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("code", "kind", "row", "column")


@admin.register(Pallet)
class PalletAdmin(admin.ModelAdmin):
    list_display = ("pallet_number", "product_name", "quantity", "location", "status", "loaded_at")
    list_filter = ("status",)
    search_fields = ("pallet_number", "barcode", "product_name")


@admin.register(Movement)
class MovementAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "pallet", "location", "username")
    list_filter = ("action",)


@admin.register(Shuttle)
class ShuttleAdmin(admin.ModelAdmin):
    list_display = ("code", "status", "battery_percent", "position", "updated_at")
