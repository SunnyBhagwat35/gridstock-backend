"""
Stock operations. Views stay thin; every rule about loading and unloading lives here.

Concurrency: each operation runs in one transaction and locks the location row
(select_for_update on Postgres; SQLite serialises writers). The partial unique indexes on
Pallet are the final guard: if two requests still race, the loser gets an IntegrityError,
which we turn into a 409 with a clear message.
"""
from dataclasses import dataclass

from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone

from .models import TRANSFER_CODE, Location, Movement, Pallet, Shuttle


@dataclass
class StockError(Exception):
    message: str
    status: int = 409
    field: str | None = None
    field_message: str | None = None  # short text under the form field; defaults to `message`


def _log(action, pallet, location, user, when):
    Movement.objects.create(action=action, pallet=pallet, location=location, user=user, username=user.username, created_at=when)


def _park_shuttle():
    # Transfers complete instantly; the shuttle ends every operation back at the transfer point.
    Shuttle.objects.filter(code="SH-01").update(position=Location.objects.get(code=TRANSFER_CODE), updated_at=timezone.now())


def load_pallet(*, user, pallet_number, barcode, product_name, quantity, location_code):
    """Palletise at A1, then the shuttle stores the pallet in `location_code`."""
    now = timezone.now()
    try:
        with transaction.atomic():
            location = Location.objects.select_for_update().get(code=location_code)
            if not location.is_storage:
                raise StockError("A1 is the transfer point and cannot store pallets.", 400, "location")
            occupant = Pallet.objects.filter(location=location, status=Pallet.Status.IN_STOCK).first()
            if occupant:
                raise StockError(
                    f"{location.code} is already occupied by {occupant.pallet_number}. Pick another location.", 409, "location",
                    f"Occupied by {occupant.pallet_number}.",
                )
            if Pallet.objects.filter(pallet_number=pallet_number, status=Pallet.Status.IN_STOCK).exists():
                raise StockError(f"Pallet {pallet_number} is already in stock.", 409, "pallet_number", "This pallet number is already in stock.")
            if Pallet.objects.filter(barcode=barcode, status=Pallet.Status.IN_STOCK).exists():
                raise StockError("Another pallet in stock already has this barcode.", 409, "barcode", "Barcode already in stock.")
            pallet = Pallet.objects.create(
                pallet_number=pallet_number, barcode=barcode, product_name=product_name, quantity=quantity,
                location=location, loaded_at=now, loaded_by=user,
            )
            _log(Movement.Action.LOAD, pallet, location, user, now)
            _park_shuttle()
            return pallet
    except Location.DoesNotExist:
        raise StockError("Unknown location.", 400, "location")
    except IntegrityError:
        # Lost a race with another session between our checks and the insert.
        raise StockError(f"{location_code} was just filled by another session. Refresh and pick another location.", 409, "location")
    except OperationalError as exc:
        # SQLite gave up waiting for another writer (busy timeout). Report a retryable conflict, not a crash.
        if "locked" not in str(exc).lower():
            raise
        raise StockError("The warehouse is busy with another operation. Try again.", 409)


def unload_pallet(*, user, location_code, expected_pallet_number=None):
    """The shuttle returns the pallet in `location_code` to A1 and it leaves stock."""
    now = timezone.now()
    try:
        with transaction.atomic():
            location = Location.objects.select_for_update().get(code=location_code)
            if not location.is_storage:
                raise StockError("A1 is the transfer point; there is nothing to unload.", 400, "location")
            pallet = Pallet.objects.select_for_update().filter(location=location, status=Pallet.Status.IN_STOCK).first()
            if pallet is None:
                raise StockError(f"{location.code} is already empty. It may have been unloaded in another session.", 409)
            if expected_pallet_number and pallet.pallet_number != expected_pallet_number:
                # The user was looking at a stale map: don't unload a pallet they didn't choose.
                raise StockError(
                    f"{location.code} now holds {pallet.pallet_number}, not {expected_pallet_number}. Check the map and try again.", 409
                )
            pallet.status = Pallet.Status.DISPATCHED
            pallet.unloaded_at = now
            pallet.unloaded_by = user
            pallet.save(update_fields=["status", "unloaded_at", "unloaded_by"])
            _log(Movement.Action.UNLOAD, pallet, location, user, now)
            _park_shuttle()
            return pallet
    except Location.DoesNotExist:
        raise StockError("Unknown location.", 400, "location")
    except OperationalError as exc:
        # SQLite gave up waiting for another writer (busy timeout). Report a retryable conflict, not a crash.
        if "locked" not in str(exc).lower():
            raise
        raise StockError("The warehouse is busy with another operation. Try again.", 409)
