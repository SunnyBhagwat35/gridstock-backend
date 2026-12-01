"""
Dashboard figures.

Daily occupancy is *derived from the pallet records*, not stored separately:
the value for a past day is the number of storage locations holding a pallet at the end
of that day (midnight in settings.TIME_ZONE), i.e. pallets loaded before midnight and not
unloaded before it. Today's value is the live count. Because the chart reads the same rows
as the map, it can never disagree with current state.
"""
from datetime import datetime, time, timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import STORAGE_CAPACITY, Pallet

AGE_BUCKETS = [("under_1_day", "Under 1 day", 0, 1), ("1_3_days", "1–3 days", 1, 3), ("3_7_days", "3–7 days", 3, 7), ("7_plus_days", "7+ days", 7, None)]


def occupied_at(moment):
    return Pallet.objects.filter(loaded_at__lt=moment).filter(Q(unloaded_at__isnull=True) | Q(unloaded_at__gte=moment)).count()


def occupancy_history(days=7):
    tz = timezone.get_current_timezone()
    today = timezone.localdate()
    out = []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        if offset == 0:
            occupied, live = Pallet.objects.filter(status=Pallet.Status.IN_STOCK).count(), True
        else:
            end_of_day = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min), tz)
            occupied, live = occupied_at(end_of_day), False
        out.append({"date": day.isoformat(), "occupied": occupied, "free": STORAGE_CAPACITY - occupied, "live": live})
    return out


def dashboard():
    now = timezone.now()
    in_stock = Pallet.objects.filter(status=Pallet.Status.IN_STOCK).select_related("location")
    occupied = in_stock.count()
    ages = []
    for key, label, lo, hi in AGE_BUCKETS:
        q = Q(loaded_at__lte=now - timedelta(days=lo))
        if hi is not None:
            q &= Q(loaded_at__gt=now - timedelta(days=hi))
        ages.append({"key": key, "label": label, "count": in_stock.filter(q).count()})
    by_row = {r["location__row"]: r["n"] for r in in_stock.values("location__row").annotate(n=Count("id"))}
    oldest = in_stock.order_by("loaded_at").first()
    return {
        "capacity": STORAGE_CAPACITY,
        "occupied": occupied,
        "free": STORAGE_CAPACITY - occupied,
        "units_in_stock": in_stock.aggregate(total=Sum("quantity"))["total"] or 0,
        "history": occupancy_history(7),
        "history_definition": "Past days: storage locations occupied at the end of the day "
        f"(midnight, {timezone.get_current_timezone_name()}), derived from pallet load/unload times. Today: live count.",
        "stock_age": ages,
        "by_row": [{"row": r, "capacity": 4 if r == 1 else 5, "occupied": by_row.get(r, 0)} for r in range(1, 6)],
        "oldest": {"pallet_number": oldest.pallet_number, "location": oldest.location.code, "loaded_at": oldest.loaded_at}
        if oldest else None,
    }
