"""
DESTRUCTIVE: wipe all pallets and movements, then run seed_demo.

Refuses to run unless the active database is SQLite and its file is exactly the one passed
with --sqlite-file, so it can never touch a hosted Postgres database or the wrong file.
"""
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from warehouse.models import Movement, Pallet


class Command(BaseCommand):
    help = "Delete all pallets and movements in the named SQLite evaluation database, then reseed it."

    def add_arguments(self, parser):
        parser.add_argument("--sqlite-file", required=True, help="Path of the SQLite file to reset (must match SQLITE_PATH).")
        parser.add_argument("--yes", action="store_true", help="Confirm the deletion.")

    def handle(self, *args, **opts):
        db = settings.DATABASES["default"]
        if db["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("reset_demo only works on a SQLite evaluation database.")
        active, named = Path(str(db["NAME"])).resolve(), Path(opts["sqlite_file"]).resolve()
        if active != named:
            raise CommandError(f"Refusing: the active database is {active}, not {named}.")
        if not opts["yes"]:
            raise CommandError("This deletes every pallet and movement. Re-run with --yes to confirm.")
        with transaction.atomic():
            moved, _ = Movement.objects.all().delete()
            pallets, _ = Pallet.objects.all().delete()
        self.stdout.write(self.style.WARNING(f"Deleted {pallets} pallet rows and {moved} movement rows from {active}."))
        call_command("seed_demo")
