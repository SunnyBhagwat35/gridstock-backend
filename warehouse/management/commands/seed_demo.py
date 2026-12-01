"""
Prepare demo accounts and warehouse data. Safe to run again and again.

- Accounts: demo_admin / demo_auditor / demo_technician (names and passwords from EVAL_* variables).
  Re-running updates role, password and active flag; it never creates duplicates.
- Locations and the shuttle: created if missing.
- Sample stock and its 7-day history: only when the database has no pallets at all, so existing
  (non-demo) data is never touched. A destructive reset is a separate command: reset_demo.
"""
import os
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from warehouse.models import COLUMNS, ROWS, TRANSFER_CODE, Location, Movement, Pallet, Shuttle

DEMO_ACCOUNTS = [
    # role, username variable, password variable, default username
    (User.Role.ADMIN, "EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD", "demo_admin"),
    (User.Role.AUDITOR, "EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD", "demo_auditor"),
    (User.Role.TECHNICIAN, "EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD", "demo_technician"),
]

# Current stock: (pallet, barcode, product, qty, location, loaded N days ago). Matches the UI prototype.
IN_STOCK = [
    ("P-1001", "8901234500011", "Basmati Rice 25kg", 40, "B1", 9),
    ("P-1002", "8901234500028", "Sunflower Oil 15L", 24, "D1", 5),
    ("P-1003", "8901234500035", "Detergent Powder 5kg", 60, "C2", 5),
    ("P-1004", "8901234500042", "Bottled Water 1L x12", 80, "E2", 4),
    ("P-1005", "8901234500059", "Wheat Flour 10kg", 50, "A3", 3),
    ("P-1006", "8901234500066", "Assam Tea 1kg", 120, "D3", 2),
    ("P-1007", "8901234500073", "Copier Paper A4", 100, "B4", 2),
    ("P-1008", "8901234500080", "Hand Sanitiser 500ml", 96, "E4", 1),
    ("P-1009", "8901234500097", "Instant Noodles x30", 45, "C5", 0),
]
# Past pallets, already dispatched: (pallet, barcode, product, qty, location, loaded N days ago, unloaded M days ago).
# Together with IN_STOCK they give end-of-day occupancy 6, 7, 7, 9, 8, 8 for the six days before today.
DISPATCHED = [
    ("P-0991", "8901234509911", "Olive Oil 5L", 30, "C1", 8, 2),
    ("P-0992", "8901234509928", "Cane Sugar 50kg", 20, "E1", 7, 2),
    ("P-0993", "8901234509935", "Masoor Dal 30kg", 35, "A2", 7, 3),
    ("P-0994", "8901234509942", "Printer Toner", 64, "B2", 6, 4),
    ("P-0995", "8901234509959", "Basmati Rice 25kg", 40, "D2", 6, 5),
    ("P-0996", "8901234509966", "Corrugated Boxes", 200, "B3", 3, 1),
    ("P-0997", "8901234509973", "Cooking Salt 1kg", 150, "C3", 3, 2),
]


class Command(BaseCommand):
    help = "Create or update demo accounts and seed sample warehouse data on an empty database (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--no-sample", action="store_true", help="Accounts, locations and shuttle only; no sample stock.")

    @transaction.atomic
    def handle(self, *args, **opts):
        self._locations()
        users = self._accounts()
        self._shuttle()
        if opts["no_sample"]:
            self.stdout.write("Sample stock skipped (--no-sample).")
        elif Pallet.objects.exists():
            self.stdout.write("Pallets already exist; sample stock left untouched.")
        else:
            self._sample_stock(users)
            self.stdout.write(self.style.SUCCESS(f"Seeded {len(IN_STOCK)} pallets in stock and {len(DISPATCHED)} past pallets."))
        self.stdout.write(self.style.SUCCESS("seed_demo finished."))

    def _locations(self):
        for row in ROWS:
            for col in COLUMNS:
                code = f"{col}{row}"
                Location.objects.get_or_create(code=code, defaults={
                    "column": col, "row": row, "kind": Location.Kind.TRANSFER if code == TRANSFER_CODE else Location.Kind.STORAGE})

    def _accounts(self):
        users = {}
        for role, user_var, pass_var, default in DEMO_ACCOUNTS:
            username = (os.environ.get(user_var) or default).strip()
            password = os.environ.get(pass_var)
            user, created = User.objects.get_or_create(username=username, defaults={"role": role})
            user.role, user.is_active = role, True
            user.is_staff = user.is_superuser = role == User.Role.ADMIN  # demo admin can open /admin/ too
            if password:
                user.set_password(password)
            elif created:
                user.set_unusable_password()
                self.stderr.write(self.style.WARNING(f"{pass_var} is not set: {username} was created without a usable password."))
            user.save()
            users[role] = user
            self.stdout.write(f"{'Created' if created else 'Updated'} {role} account {username}.")
        return users

    def _shuttle(self):
        _, created = Shuttle.objects.get_or_create(code="SH-01", defaults={
            "name": "Shuttle 1", "status": Shuttle.Status.IDLE, "battery_percent": 82,
            "position": Location.objects.get(code=TRANSFER_CODE)})
        self.stdout.write("Created shuttle SH-01." if created else "Shuttle SH-01 already present.")

    def _sample_stock(self, users):
        tz, now, today = timezone.get_current_timezone(), timezone.now(), timezone.localdate()
        start_of_today = timezone.make_aware(datetime.combine(today, time.min), tz)
        tech, admin = users.get(User.Role.TECHNICIAN), users.get(User.Role.ADMIN)
        locs = {loc.code: loc for loc in Location.objects.all()}

        def at(days_ago, hour, minute):
            if days_ago == 0:  # "today" must not be in the future, whatever time the seed runs
                return max(start_of_today + timedelta(minutes=1), now - timedelta(minutes=25 + minute))
            return timezone.make_aware(datetime.combine(today - timedelta(days=days_ago), time(hour, minute)), tz)

        def record(action, pallet, when, user):
            Movement.objects.create(action=action, pallet=pallet, location=pallet.location, user=user,
                                    username=user.username if user else "system", created_at=when)

        for i, (num, code, name, qty, loc, loaded, unloaded) in enumerate(DISPATCHED):
            p = Pallet.objects.create(pallet_number=num, barcode=code, product_name=name, quantity=qty, location=locs[loc],
                                      status=Pallet.Status.DISPATCHED, loaded_at=at(loaded, 9, i * 7), loaded_by=tech,
                                      unloaded_at=at(unloaded, 15, 30 + i), unloaded_by=tech)
            record(Movement.Action.LOAD, p, p.loaded_at, tech)
            record(Movement.Action.UNLOAD, p, p.unloaded_at, tech)
        for i, (num, code, name, qty, loc, loaded) in enumerate(IN_STOCK):
            who = admin if i % 3 == 0 else tech
            p = Pallet.objects.create(pallet_number=num, barcode=code, product_name=name, quantity=qty, location=locs[loc],
                                      loaded_at=at(loaded, 10, i * 6), loaded_by=who)
            record(Movement.Action.LOAD, p, p.loaded_at, who)
