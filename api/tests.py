import json
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from bookings.models import Booking
from maintenance.services import report_maintenance
from rab_machinery_system.test_helpers import (
    TEST_PASSWORD,
    make_category,
    make_customer,
    make_machinery,
    make_owner,
    make_rab,
)


class ApiTestBase(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.owner = make_owner("api_owner")
        self.other_owner = make_owner("api_owner2")
        self.customer = make_customer("api_customer")
        self.other_customer = make_customer("api_customer2")
        self.rab = make_rab("api_rab")
        self.category = make_category("Tractors")
        self.machinery = make_machinery(
            self.owner, name="API Tractor", latitude=Decimal("-1.950000"), longitude=Decimal("30.060000")
        )
        self.start = timezone.now() + timedelta(days=2)
        self.end = self.start + timedelta(days=3)


class JwtAuthTests(ApiTestBase):
    def test_token_login_refresh_and_me(self):
        resp = self.api.post(
            reverse("token_obtain_pair"),
            {"username": "api_owner", "password": TEST_PASSWORD},
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        tokens = resp.json()
        self.assertIn("access", tokens)
        self.assertIn("refresh", tokens)

        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        me = self.api.get(reverse("api_me"))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["username"], "api_owner")
        self.assertEqual(me.json()["role"], "owner")
        self.assertNotIn("password", me.json())

        self.api.credentials()
        refreshed = self.api.post(
            reverse("token_refresh"), {"refresh": tokens["refresh"]}, format="json"
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn("access", refreshed.json())

    def test_me_requires_authentication(self):
        self.assertEqual(self.api.get(reverse("api_me")).status_code, 401)

    def test_wrong_password_gives_401(self):
        resp = self.api.post(
            reverse("token_obtain_pair"),
            {"username": "api_owner", "password": "bad-password"},
            format="json",
        )
        self.assertEqual(resp.status_code, 401)


class MachineryApiTests(ApiTestBase):
    def payload(self, **overrides):
        data = {
            "name": "API New Tractor",
            "category": self.category.pk,
            "machinery_type": "tractor",
            "registration_number": "API-REG-999",
            "province": "Eastern",
            "district": "Kayonza",
            "sector": "Sector X",
            "cell": "Cell Y",
            "daily_price": "30000",
            "weekly_price": "150000",
            "is_available": True,
            "operational_status": "available",
        }
        data.update(overrides)
        return data

    def test_public_list_shows_only_bookable_machinery(self):
        hidden = make_machinery(self.owner, name="Hidden API Machine", is_available=False)
        resp = self.api.get("/api/machinery/")
        self.assertEqual(resp.status_code, 200)
        names = [item["name"] for item in resp.json()["results"]]
        self.assertIn("API Tractor", names)
        self.assertNotIn("Hidden API Machine", names)
        # Detail of hidden machine is 404 for the public.
        self.assertEqual(self.api.get(f"/api/machinery/{hidden.pk}/").status_code, 404)

    def test_public_api_does_not_expose_exact_coordinates_or_gps_id(self):
        self.machinery.gps_device_id = "GPS-SECRET-001"
        self.machinery.save(update_fields=["gps_device_id"])
        resp = self.api.get("/api/machinery/")
        self.assertEqual(resp.status_code, 200)
        item = [r for r in resp.json()["results"] if r["id"] == self.machinery.pk][0]
        self.assertNotIn("latitude", item)
        self.assertNotIn("longitude", item)
        self.assertNotIn("gps_device_id", item)

        detail = self.api.get(f"/api/machinery/{self.machinery.pk}/")
        self.assertEqual(detail.status_code, 200)
        data = detail.json()
        self.assertNotIn("latitude", data)
        self.assertNotIn("longitude", data)
        self.assertNotIn("gps_device_id", data)

    def test_owner_and_rab_see_exact_coordinates_in_api(self):
        self.machinery.gps_device_id = "GPS-SECRET-001"
        self.machinery.save(update_fields=["gps_device_id"])
        self.api.force_authenticate(self.owner)
        detail = self.api.get(f"/api/machinery/{self.machinery.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertIn("latitude", detail.json())
        self.assertIn("gps_device_id", detail.json())
        self.api.force_authenticate(self.rab)
        detail = self.api.get(f"/api/machinery/{self.machinery.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertIn("latitude", detail.json())
        self.assertIn("gps_device_id", detail.json())
        self.api.force_authenticate(None)

    def test_list_filter_by_district_and_type(self):
        make_machinery(self.owner, name="Musanze Machine", province="Northern", district="Musanze")
        resp = self.api.get("/api/machinery/?district=Kayonza&machinery_type=tractor")
        names = [item["name"] for item in resp.json()["results"]]
        self.assertEqual(names, ["API Tractor"])

    def test_owner_creates_machinery(self):
        self.api.force_authenticate(self.owner)
        resp = self.api.post("/api/machinery/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        data = resp.json()
        self.assertEqual(data["owner"], self.owner.owner_profile.pk)
        self.assertTrue(data["machinery_id"].startswith("RAB-"))
        self.assertFalse(data["is_bookable"])

    def test_customer_cannot_create_machinery(self):
        self.api.force_authenticate(self.customer)
        resp = self.api.post("/api/machinery/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 403)

    def test_anonymous_cannot_create_machinery(self):
        resp = self.api.post("/api/machinery/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 401)

    def test_negative_and_invalid_values_rejected(self):
        self.api.force_authenticate(self.owner)
        resp = self.api.post("/api/machinery/", self.payload(daily_price="-5"), format="json")
        self.assertEqual(resp.status_code, 400)
        resp = self.api.post(
            "/api/machinery/", self.payload(province="Kigali City", district="Kayonza"), format="json"
        )
        self.assertEqual(resp.status_code, 400)
        resp = self.api.post(
            "/api/machinery/", self.payload(operational_status="malfunctioning"), format="json"
        )
        self.assertEqual(resp.status_code, 400)

    def test_owner_updates_only_own_machinery(self):
        self.api.force_authenticate(self.owner)
        resp = self.api.patch(f"/api/machinery/{self.machinery.pk}/", {"name": "Renamed Tractor"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["name"], "Renamed Tractor")

        other = make_machinery(self.other_owner, name="Other Owner Tractor")
        resp = self.api.patch(f"/api/machinery/{other.pk}/", {"name": "Hijacked"}, format="json")
        self.assertEqual(resp.status_code, 404)
        other.refresh_from_db()
        self.assertEqual(other.name, "Other Owner Tractor")

    def test_availability_action_and_maintenance_block(self):
        self.api.force_authenticate(self.owner)
        url = f"/api/machinery/{self.machinery.pk}/availability/"
        resp = self.api.patch(url, {"is_available": False}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()["is_available"])

        resp = self.api.patch(url, {"operational_status": "malfunctioning"}, format="json")
        self.assertEqual(resp.status_code, 400)

        report_maintenance(self.machinery, self.owner, "API issue", "Details")
        resp = self.api.patch(url, {"is_available": True}, format="json")
        self.assertEqual(resp.status_code, 400)
        resp = self.api.patch(url, {"operational_status": "idle"}, format="json")
        self.assertEqual(resp.status_code, 400)

        # Another owner cannot use the action on this machine.
        self.api.force_authenticate(self.other_owner)
        self.assertEqual(self.api.patch(url, {"is_available": True}, format="json").status_code, 404)

    def test_machinery_locations_action_is_protected(self):
        from tracking.services import record_location
        from tracking.models import MachineryLocation

        record_location(self.machinery, "-2.0", "29.5", source=MachineryLocation.Source.MANUAL, recorded_by=self.owner)
        url = f"/api/machinery/{self.machinery.pk}/locations/"
        self.api.force_authenticate(self.owner)
        self.assertEqual(self.api.get(url).status_code, 200)
        self.api.force_authenticate(self.rab)
        self.assertEqual(self.api.get(url).status_code, 200)
        self.api.force_authenticate(self.other_owner)
        self.assertEqual(self.api.get(url).status_code, 404)
        self.api.force_authenticate(self.customer)
        self.assertEqual(self.api.get(url).status_code, 403)


class NearbyApiTests(ApiTestBase):
    def test_nearby_requires_login(self):
        resp = self.api.get("/api/machinery/nearby/?lat=-1.94&lng=30.06")
        self.assertEqual(resp.status_code, 401)

    def test_nearby_returns_sorted_approximate_distance(self):
        make_machinery(self.owner, name="Far Tractor", latitude=Decimal("-2.600000"), longitude=Decimal("29.740000"))
        self.api.force_authenticate(self.customer)
        resp = self.api.get("/api/machinery/nearby/?lat=-1.9441&lng=30.0619")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        names = [r["name"] for r in data["results"]]
        self.assertEqual(names, ["API Tractor", "Far Tractor"])
        self.assertLess(data["results"][0]["distance_km"], data["results"][1]["distance_km"])
        # Exact coordinates are not exposed by the nearby endpoint.
        self.assertNotIn("latitude", data["results"][0])
        self.assertNotIn("longitude", data["results"][0])
        self.assertIn("daily_price", data["results"][0])

    def test_nearby_validates_coordinates(self):
        self.api.force_authenticate(self.customer)
        self.assertEqual(self.api.get("/api/machinery/nearby/").status_code, 400)
        self.assertEqual(self.api.get("/api/machinery/nearby/?lat=120&lng=30").status_code, 400)
        self.assertEqual(self.api.get("/api/machinery/nearby/?lat=abc&lng=30").status_code, 400)


class BookingApiTests(ApiTestBase):
    def payload(self, **overrides):
        data = {
            "machinery": self.machinery.pk,
            "rental_type": "daily",
            "start_date": self.start.isoformat(),
            "end_date": self.end.isoformat(),
            "note": "API booking",
        }
        data.update(overrides)
        return data

    def test_customer_creates_booking(self):
        self.api.force_authenticate(self.customer)
        resp = self.api.post("/api/bookings/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 201, resp.content)
        data = resp.json()
        self.assertEqual(data["status"], "pending")
        self.assertEqual(Decimal(data["total_amount"]), Decimal("120000.00"))
        self.assertEqual(data["daily_price"], "40000.00")

    def test_only_customers_create_bookings(self):
        self.api.force_authenticate(self.owner)
        self.assertEqual(self.api.post("/api/bookings/", self.payload(), format="json").status_code, 403)
        self.api.force_authenticate(self.rab)
        self.assertEqual(self.api.post("/api/bookings/", self.payload(), format="json").status_code, 403)

    def test_invalid_dates_and_past_dates_rejected(self):
        self.api.force_authenticate(self.customer)
        resp = self.api.post("/api/bookings/", self.payload(end_date=self.start.isoformat()), format="json")
        self.assertEqual(resp.status_code, 400)
        past = timezone.now() - timedelta(days=1)
        resp = self.api.post(
            "/api/bookings/",
            self.payload(start_date=past.isoformat(), end_date=(past + timedelta(days=2)).isoformat()),
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)

    def test_accept_flow_and_overlap_prevention(self):
        self.api.force_authenticate(self.customer)
        first = self.api.post("/api/bookings/", self.payload(), format="json").json()
        # Owner accepts.
        self.api.force_authenticate(self.owner)
        accept_url = f"/api/bookings/{first['id']}/accept/"
        resp = self.api.post(accept_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "confirmed")
        # Overlapping request fails.
        self.api.force_authenticate(self.other_customer)
        overlapping = self.payload(start_date=(self.start + timedelta(days=1)).isoformat(),
                                   end_date=(self.end + timedelta(days=1)).isoformat())
        resp = self.api.post("/api/bookings/", overlapping, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_booking_permissions_and_visibility(self):
        self.api.force_authenticate(self.customer)
        booking = self.api.post("/api/bookings/", self.payload(), format="json").json()
        url = f"/api/bookings/{booking['id']}/"

        # Another customer cannot see or cancel the booking.
        self.api.force_authenticate(self.other_customer)
        self.assertEqual(self.api.get(url).status_code, 404)
        self.assertEqual(self.api.post(url + "cancel/").status_code, 404)

        # Another owner cannot accept it.
        self.api.force_authenticate(self.other_owner)
        self.assertEqual(self.api.post(url + "accept/").status_code, 404)
        self.assertEqual(self.api.get(url).status_code, 404)

        # Customer cancels own pending booking.
        self.api.force_authenticate(self.customer)
        resp = self.api.post(url + "cancel/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "cancelled")

    def test_owner_reject_and_rab_visibility(self):
        self.api.force_authenticate(self.customer)
        booking = self.api.post("/api/bookings/", self.payload(), format="json").json()
        self.api.force_authenticate(self.owner)
        resp = self.api.post(f"/api/bookings/{booking['id']}/reject/", {"reason": "Unavailable"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "rejected")
        self.assertEqual(resp.json()["rejection_reason"], "Unavailable")

        self.api.force_authenticate(self.rab)
        self.assertEqual(self.api.get("/api/bookings/").json()["count"], 1)
        self.assertEqual(self.api.get(f"/api/bookings/{booking['id']}/").status_code, 200)

    def test_owner_cannot_accept_other_owners_booking(self):
        self.api.force_authenticate(self.customer)
        booking = self.api.post("/api/bookings/", self.payload(), format="json").json()
        self.api.force_authenticate(self.other_owner)
        self.assertEqual(self.api.post(f"/api/bookings/{booking['id']}/accept/").status_code, 404)


class MaintenanceApiTests(ApiTestBase):
    def test_owner_reports_and_resolves_and_customer_is_blocked(self):
        self.api.force_authenticate(self.owner)
        resp = self.api.post(
            "/api/maintenance/",
            {"machinery": self.machinery.pk, "title": "API problem", "description": "Details"},
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        record = resp.json()
        self.assertEqual(record["status"], "reported")
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.operational_status, "malfunctioning")

        self.api.force_authenticate(self.customer)
        self.assertEqual(self.api.get("/api/maintenance/").status_code, 403)

        self.api.force_authenticate(self.owner)
        resp = self.api.patch(
            f"/api/maintenance/{record['id']}/status/",
            {"status": "resolved", "resolution_notes": "Fixed"},
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "resolved")
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.operational_status, "available")

        self.api.force_authenticate(self.rab)
        self.assertEqual(self.api.get("/api/maintenance/").json()["count"], 1)

    def test_owner_cannot_report_for_other_machinery(self):
        other = make_machinery(self.other_owner)
        self.api.force_authenticate(self.owner)
        resp = self.api.post(
            "/api/maintenance/",
            {"machinery": other.pk, "title": "Fake", "description": "Not mine"},
            format="json",
        )
        self.assertEqual(resp.status_code, 403)

    def test_other_owner_cannot_update_status(self):
        self.api.force_authenticate(self.owner)
        record = self.api.post(
            "/api/maintenance/",
            {"machinery": self.machinery.pk, "title": "Issue", "description": "Details"},
            format="json",
        ).json()
        self.api.force_authenticate(self.other_owner)
        resp = self.api.patch(f"/api/maintenance/{record['id']}/status/", {"status": "resolved"}, format="json")
        self.assertEqual(resp.status_code, 404)


class RabApiTests(ApiTestBase):
    def test_rab_endpoints_are_admin_only(self):
        urls = [
            reverse("api_rab_dashboard"),
            reverse("api_rab_machinery"),
            reverse("api_rab_owners"),
            reverse("api_rab_reports"),
        ]
        for url in urls:
            self.assertEqual(self.api.get(url).status_code, 401)
            self.api.force_authenticate(self.customer)
            self.assertEqual(self.api.get(url).status_code, 403)
            self.api.force_authenticate(self.owner)
            self.assertEqual(self.api.get(url).status_code, 403)
            self.api.force_authenticate(self.rab)
            self.assertEqual(self.api.get(url).status_code, 200)
            self.api.force_authenticate(None)

    def test_rab_dashboard_and_reports_data(self):
        report_maintenance(self.machinery, self.owner, "Rab test", "Details")
        self.api.force_authenticate(self.rab)
        data = self.api.get(reverse("api_rab_dashboard")).json()
        self.assertEqual(data["total_machinery"], 1)
        self.assertEqual(data["total_owners"], 2)
        self.assertEqual(data["total_customers"], 2)
        self.assertEqual(data["malfunctioning"], 1)
        self.assertEqual(data["by_district"][0]["district"], "Kayonza")
        reports = self.api.get(reverse("api_rab_reports")).json()
        self.assertEqual(reports["summary"]["total_machinery"], 1)
        owners = self.api.get(reverse("api_rab_owners")).json()
        self.assertEqual(len(owners), 2)

    def test_schema_and_swagger_available(self):
        resp = self.api.get(reverse("schema"), HTTP_ACCEPT="application/vnd.oai.openapi+json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.api.get(reverse("swagger-ui")).status_code, 200)


class NewFeatureApiTests(ApiTestBase):
    def _make_booking(self):
        self.api.force_authenticate(self.customer)
        b = self.api.post("/api/bookings/", {
            "machinery": self.machinery.pk,
            "rental_type": "daily",
            "start_date": self.start.isoformat(),
            "end_date": self.end.isoformat(),
        }, format="json").json()
        self.api.force_authenticate(self.owner)
        self.api.post(f"/api/bookings/{b['id']}/accept/")
        return b

    def test_simulated_payment_completes(self):
        b = self._make_booking()
        self.api.force_authenticate(self.customer)
        resp = self.api.post(f"/api/bookings/{b['id']}/pay/", {"method": "mobile_money"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.json()["status"], "completed")

    def test_rating_requires_completed_booking(self):
        b = self._make_booking()
        self.api.force_authenticate(self.customer)
        resp = self.api.post(f"/api/bookings/{b['id']}/rate/", {"score": 5, "comment": "Good"}, format="json")
        self.assertEqual(resp.status_code, 400)
        # complete booking then rate
        self.api.force_authenticate(self.owner)
        # make the rental period already started
        from django.utils import timezone
        from datetime import timedelta
        from bookings.models import Booking
        Booking.objects.filter(pk=b['id']).update(start_date=timezone.now() - timedelta(minutes=1))
        self.api.post(f"/api/bookings/{b['id']}/start/")
        self.api.post(f"/api/bookings/{b['id']}/complete/")
        self.api.force_authenticate(self.customer)
        resp = self.api.post(f"/api/bookings/{b['id']}/rate/", {"score": 5, "comment": "Good"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["score"], 5)

    def test_work_session_area_estimate(self):
        self.machinery.implement_width = 2
        self.machinery.save(update_fields=["implement_width"])
        self.api.force_authenticate(self.owner)
        start = self.api.post("/api/work-sessions/start/", {"machinery": self.machinery.pk}, format="json")
        self.assertEqual(start.status_code, 201)
        sid = start.json()["id"]
        stop = self.api.post(f"/api/work-sessions/{sid}/stop/", {"distance_m": 5000}, format="json")
        self.assertEqual(stop.status_code, 200)
        self.assertEqual(str(stop.json()["estimated_area_ha"]), "1.0000")

    def test_rab_can_verify_owner_and_machine(self):
        self.api.force_authenticate(self.rab)
        resp = self.api.post(f"/api/rab/verify/owner/{self.owner.owner_profile.pk}/", {"verification_status": "verified"}, format="json")
        self.assertEqual(resp.status_code, 200)
        resp = self.api.post(f"/api/rab/verify/machinery/{self.machinery.pk}/", {"verification_status": "verified"}, format="json")
        self.assertEqual(resp.status_code, 200)

    def test_messages_and_notifications(self):
        self.api.force_authenticate(self.rab)
        resp = self.api.post("/api/messages/send/", {"recipient": self.owner.pk, "subject": "Hello", "body": "Check your machine"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.api.force_authenticate(self.owner)
        msgs = self.api.get("/api/messages/")
        self.assertEqual(msgs.status_code, 200)
        self.assertTrue(len(msgs.json()["results"]) >= 1)
        notifs = self.api.get("/api/notifications/")
        self.assertEqual(notifs.status_code, 200)
        self.assertTrue(len(notifs.json()["results"]) >= 1)

    def test_cultivated_land_report(self):
        self.machinery.implement_width = 2
        self.machinery.save(update_fields=["implement_width"])
        self.api.force_authenticate(self.owner)
        s = self.api.post("/api/work-sessions/start/", {"machinery": self.machinery.pk}, format="json").json()
        self.api.post(f"/api/work-sessions/{s['id']}/stop/", {"distance_m": 5000}, format="json")
        self.api.force_authenticate(self.rab)
        resp = self.api.get("/api/rab/cultivated-land/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("total_estimated_area_ha", resp.json())

    def test_nearby_sector_and_date_filter(self):
        self.api.force_authenticate(self.customer)
        resp = self.api.get("/api/machinery/nearby/?lat=-1.94&lng=30.06&sector=Test")
        self.assertEqual(resp.status_code, 200)
