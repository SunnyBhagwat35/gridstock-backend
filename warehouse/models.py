from django.conf import settings
from django.db import models
from django.db.models import Q

COLUMNS = "ABCDE"
ROWS = range(1, 6)
TRANSFER_CODE = "A1"
STORAGE_CAPACITY = 24


class Location(models.Model):
    """One cell of the 5x5 floor. Created by migration 0002, never by users."""

    class Kind(models.TextChoices):
        TRANSFER = "transfer", "Transfer point"
        STORAGE = "storage", "Storage"

    code = models.CharField(max_length=2, unique=True)
    column = models.CharField(max_length=1)
    row = models.PositiveSmallIntegerField()
    kind = models.CharField(max_length=10, choices=Kind.choices)

    class Meta:
        ordering = ["row", "column"]
        constraints = [models.UniqueConstraint(fields=["column", "row"], name="unique_grid_cell")]

    def __str__(self):
        return self.code

    @property
    def is_storage(self):
        return self.kind == self.Kind.STORAGE


class Pallet(models.Model):
    """A pallet record. It stays after unload (status=dispatched) so history and audits survive."""

    class Status(models.TextChoices):
        IN_STOCK = "in_stock", "In stock"
        DISPATCHED = "dispatched", "Dispatched"

    pallet_number = models.CharField(max_length=20)
    barcode = models.CharField(max_length=14)
    product_name = models.CharField(max_length=80)
    quantity = models.PositiveIntegerField()
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="pallets")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_STOCK)
    loaded_at = models.DateTimeField()
    loaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    unloaded_at = models.DateTimeField(null=True, blank=True)
    unloaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-loaded_at"]
        constraints = [
            # The database itself refuses a second pallet in a slot or a duplicate number/barcode in stock,
            # so two sessions racing for the same location cannot both succeed.
            models.UniqueConstraint(fields=["location"], condition=Q(status="in_stock"), name="one_pallet_per_location"),
            models.UniqueConstraint(fields=["pallet_number"], condition=Q(status="in_stock"), name="unique_pallet_number_in_stock"),
            models.UniqueConstraint(fields=["barcode"], condition=Q(status="in_stock"), name="unique_barcode_in_stock"),
            models.CheckConstraint(condition=Q(quantity__gte=1) & Q(quantity__lte=10000), name="quantity_in_range"),
        ]
        indexes = [models.Index(fields=["status", "loaded_at"]), models.Index(fields=["unloaded_at"])]

    def __str__(self):
        return f"{self.pallet_number} @ {self.location_id}"


class Movement(models.Model):
    """Append-only activity log: every load and unload, who did it and when."""

    class Action(models.TextChoices):
        LOAD = "load", "Load"
        UNLOAD = "unload", "Unload"

    action = models.CharField(max_length=8, choices=Action.choices)
    pallet = models.ForeignKey(Pallet, on_delete=models.CASCADE, related_name="movements")
    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    username = models.CharField(max_length=150)  # kept even if the account is later removed
    created_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at", "-id"]


class Shuttle(models.Model):
    class Status(models.TextChoices):
        IDLE = "idle", "Idle"
        BUSY = "busy", "Busy"
        CHARGING = "charging", "Charging"
        OFFLINE = "offline", "Offline"
        FAULT = "fault", "Fault"

    code = models.CharField(max_length=16, unique=True)
    name = models.CharField(max_length=40)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.IDLE)
    battery_percent = models.PositiveSmallIntegerField()
    position = models.ForeignKey(Location, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(battery_percent__lte=100), name="battery_0_100")]

    def __str__(self):
        return self.code
