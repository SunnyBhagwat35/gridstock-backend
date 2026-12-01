from datetime import timedelta
from unittest import mock

from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import User
from warehouse import services
from warehouse.models import Location, Movement, Pallet, Shuttle

PW = "Str0ng-local-test-pass"
GOOD = {"pallet_number": "p-2001", "barcode": "8901234520010", "product_name": "  Cane   Sugar 50kg ", "quantity": 30, "location": "c3"}


def client_for(user):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.get_or_create(user=user)[0].key}")
    return c


class BaseCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("t_admin", password=PW, role="admin")
        cls.auditor = User.objects.create_user("t_auditor", password=PW, role="auditor")
        cls.tech = User.objects.create_user("t_tech", password=PW, role="technician")
        Shuttle.objects.create(code="SH-01", name="Shuttle 1", battery_percent=82, position=Location.objects.get(code="A1"))


class HealthAndAuthTests(BaseCase):
    def test_health_is_public(self):
        self.assertEqual(APIClient().get("/health/").status_code, 200)

    def test_grid_exists_after_migrate(self):
        self.assertEqual(Location.objects.count(), 25)
        self.assertEqual(Location.objects.filter(kind="transfer").get().code, "A1")

    def test_login_returns_token_and_role(self):
        r = APIClient().post("/api/auth/login/", {"username": "t_tech", "password": PW}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["user"]["role"], "technician")
        self.assertTrue(r.data["token"])

    def test_bad_password_and_removed_user_get_same_error(self):
        bad = APIClient().post("/api/auth/login/", {"username": "t_tech", "password": "nope"}, format="json")
        User.objects.filter(pk=self.auditor.pk).update(is_active=False)
        removed = APIClient().post("/api/auth/login/", {"username": "t_auditor", "password": PW}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.data, removed.data)

    def test_api_requires_auth(self):
        for url in ["/api/locations/", "/api/pallets/", "/api/shuttle/", "/api/movements/", "/api/auth/me/"]:
            self.assertEqual(APIClient().get(url).status_code, 401, url)

    def test_logout_revokes_token(self):
        c = client_for(self.tech)
        self.assertEqual(c.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(c.get("/api/auth/me/").status_code, 401)


class RolePermissionTests(BaseCase):
    def test_auditor_cannot_change_stock(self):
        c = client_for(self.auditor)
        self.assertEqual(c.post("/api/operations/load/", GOOD, format="json").status_code, 403)
        self.assertEqual(c.post("/api/operations/unload/", {"location": "B1"}, format="json").status_code, 403)

    def test_technician_cannot_see_dashboard_or_users(self):
        c = client_for(self.tech)
        self.assertEqual(c.get("/api/dashboard/").status_code, 403)
        self.assertEqual(c.get("/api/users/").status_code, 403)

    def test_auditor_dashboard_but_not_users(self):
        c = client_for(self.auditor)
        self.assertEqual(c.get("/api/dashboard/").status_code, 200)
        self.assertEqual(c.get("/api/users/").status_code, 403)

    def test_every_role_sees_map_and_shuttle(self):
        for u in (self.admin, self.auditor, self.tech):
            c = client_for(u)
            self.assertEqual(c.get("/api/locations/").status_code, 200)
            self.assertEqual(c.get("/api/shuttle/").data["code"], "SH-01")


class LoadUnloadTests(BaseCase):
    def test_load_normalises_and_stores(self):
        r = client_for(self.tech).post("/api/operations/load/", GOOD, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data["pallet_number"], r.data["location"], r.data["product_name"]), ("P-2001", "C3", "Cane Sugar 50kg"))
        self.assertEqual(Movement.objects.get().action, "load")
        cell = next(c for c in client_for(self.auditor).get("/api/locations/").data["locations"] if c["code"] == "C3")
        self.assertEqual(cell["status"], "occupied")

    def test_field_validation(self):
        bad = {"pallet_number": "x", "barcode": "12ab", "product_name": " ", "quantity": 0, "location": "F9"}
        r = client_for(self.tech).post("/api/operations/load/", bad, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(set(r.data), {"pallet_number", "barcode", "product_name", "quantity", "location"})

    def test_transfer_point_cannot_store(self):
        r = client_for(self.tech).post("/api/operations/load/", {**GOOD, "location": "A1"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("location", r.data)

    def test_occupied_location_and_duplicates_conflict(self):
        c = client_for(self.tech)
        c.post("/api/operations/load/", GOOD, format="json")
        same_slot = c.post("/api/operations/load/", {**GOOD, "pallet_number": "P-2002", "barcode": "8901234520027"}, format="json")
        dup_number = c.post("/api/operations/load/", {**GOOD, "location": "D4", "barcode": "8901234520027"}, format="json")
        dup_barcode = c.post("/api/operations/load/", {**GOOD, "location": "D4", "pallet_number": "P-2002"}, format="json")
        self.assertEqual([same_slot.status_code, dup_number.status_code, dup_barcode.status_code], [409, 409, 409])
        self.assertIn("location", same_slot.data)
        self.assertIn("pallet_number", dup_number.data)
        self.assertIn("barcode", dup_barcode.data)

    def test_race_lost_at_the_database_becomes_409(self):
        with mock.patch.object(Pallet.objects, "create", side_effect=IntegrityError("unique")):
            r = client_for(self.tech).post("/api/operations/load/", GOOD, format="json")
        self.assertEqual(r.status_code, 409)

    def test_database_rejects_second_pallet_in_slot(self):
        services.load_pallet(user=self.tech, pallet_number="P-1", barcode="12345678", product_name="a", quantity=1, location_code="B2")
        with self.assertRaises(IntegrityError):
            Pallet.objects.create(pallet_number="P-2", barcode="12345679", product_name="b", quantity=1,
                                  location=Location.objects.get(code="B2"), loaded_at=timezone.now())

    def test_unload_dispatches_and_frees_slot(self):
        c = client_for(self.tech)
        c.post("/api/operations/load/", GOOD, format="json")
        r = c.post("/api/operations/unload/", {"location": "C3", "pallet_number": "P-2001"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Pallet.objects.get().status, "dispatched")
        again = c.post("/api/operations/unload/", {"location": "C3"}, format="json")
        self.assertEqual(again.status_code, 409)
        # the number can be reused once the first pallet has left stock
        self.assertEqual(c.post("/api/operations/load/", GOOD, format="json").status_code, 201)

    def test_unload_with_stale_pallet_number_is_refused(self):
        c = client_for(self.tech)
        c.post("/api/operations/load/", GOOD, format="json")
        r = c.post("/api/operations/unload/", {"location": "C3", "pallet_number": "P-9999"}, format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(Pallet.objects.get().status, "in_stock")

    def test_unload_transfer_point_rejected(self):
        self.assertEqual(client_for(self.tech).post("/api/operations/unload/", {"location": "A1"}, format="json").status_code, 400)


class UserAdminTests(BaseCase):
    def test_admin_creates_user_with_valid_password(self):
        c = client_for(self.admin)
        weak = c.post("/api/users/", {"username": "new.tech", "role": "technician", "password": "short"}, format="json")
        spaced = c.post("/api/users/", {"username": "new.tech", "role": "technician", "password": "has spaces in it ok"}, format="json")
        ok = c.post("/api/users/", {"username": "New.Tech", "role": "technician", "password": PW}, format="json")
        self.assertEqual((weak.status_code, spaced.status_code, ok.status_code), (400, 400, 201))
        self.assertEqual(ok.data["username"], "new.tech")

    def test_admin_role_cannot_be_assigned_through_api(self):
        r = client_for(self.admin).post("/api/users/", {"username": "boss", "role": "admin", "password": PW}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_remove_access_revokes_token(self):
        tech_client = client_for(self.tech)
        r = client_for(self.admin).patch(f"/api/users/{self.tech.pk}/", {"is_active": False}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(tech_client.get("/api/locations/").status_code, 401)

    def test_admin_cannot_lock_themselves_out(self):
        r = client_for(self.admin).patch(f"/api/users/{self.admin.pk}/", {"is_active": False}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_reset_password_signs_user_out(self):
        tech_client = client_for(self.tech)
        r = client_for(self.admin).post(f"/api/users/{self.tech.pk}/set-password/", {"password": "An0ther-long-pass"}, format="json")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(tech_client.get("/api/auth/me/").status_code, 401)
        self.assertTrue(User.objects.get(pk=self.tech.pk).check_password("An0ther-long-pass"))


class SeedAndHistoryTests(TestCase):
    env = {"EVAL_ADMIN_USERNAME": "demo_admin", "EVAL_ADMIN_PASSWORD": "Adm1n-local-pass",
           "EVAL_AUDITOR_USERNAME": "demo_auditor", "EVAL_AUDITOR_PASSWORD": "Aud1t-local-pass",
           "EVAL_TECHNICIAN_USERNAME": "demo_technician", "EVAL_TECHNICIAN_PASSWORD": "Tech1-local-pass"}

    def test_seed_is_idempotent_and_reads_env(self):
        with mock.patch.dict("os.environ", self.env):
            call_command("seed_demo", stdout=mock.MagicMock())
            call_command("seed_demo", stdout=mock.MagicMock())
        self.assertEqual(User.objects.filter(username__startswith="demo_").count(), 3)
        self.assertTrue(User.objects.get(username="demo_auditor").check_password("Aud1t-local-pass"))
        self.assertEqual(Pallet.objects.filter(status="in_stock").count(), 9)
        self.assertEqual(Shuttle.objects.count(), 1)

    def test_seed_leaves_existing_stock_alone(self):
        user = User.objects.create_user("someone", password=PW, role="technician")
        services.load_pallet(user=user, pallet_number="P-OWN", barcode="11112222", product_name="Mine", quantity=5, location_code="E5")
        with mock.patch.dict("os.environ", self.env):
            call_command("seed_demo", stdout=mock.MagicMock())
        self.assertEqual(list(Pallet.objects.values_list("pallet_number", flat=True)), ["P-OWN"])

    def test_history_is_reproducible_and_matches_live(self):
        with mock.patch.dict("os.environ", self.env):
            call_command("seed_demo", stdout=mock.MagicMock())
        admin = User.objects.get(username="demo_admin")
        data = client_for(admin).get("/api/dashboard/").data
        self.assertEqual([d["occupied"] for d in data["history"]], [6, 7, 7, 9, 8, 8, 9])
        self.assertTrue(data["history"][-1]["live"])
        self.assertEqual(data["occupied"], 9)
        self.assertEqual(sum(b["count"] for b in data["stock_age"]), 9)

    def test_reset_demo_refuses_other_database(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command("reset_demo", "--sqlite-file", "not-the-active.sqlite3", "--yes")
