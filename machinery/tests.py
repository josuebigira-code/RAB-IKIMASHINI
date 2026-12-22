from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from machinery.models import Machinery, MachineryCategory, RentalPrice
from machinery.services import bookable_machinery, haversine_km, nearby_machinery
from rab_machinery_system.test_helpers import (
    make_customer,
    make_machinery,
    make_owner,
    make_rab,
)


class MachineryRegistrationTests(TestCase):
    def setUp(self):
        self.owner = make_owner("owner1")
        self.other_owner = make_owner("owner2")
        self.customer = make_customer("customer1")
        self.category = MachineryCategory.objects.get_or_create(name="Tractors")[0]

    def payload(self, **overrides):
        data = {
            "name": "Test Tractor",
            "category": self.category.pk,
            "machinery_type": Machinery.Type.TRACTOR,
            "registration_number": "TEST-REG-001",
            "description": "A test tractor",
            "manufacturer": "TestMake",
            "model": "T1",
            "year_of_manufacture": 2020,
            "province": "Eastern",
            "district": "Kayonza",
            "sector": "Test Sector",
            "cell": "Test Cell",
            "latitude": "-1.883300",
            "longitude": "30.616700",
            "gps_device_id": "",
            "daily_price": "50000",
            "weekly_price": "280000",
            "is_available": "on",
            "operational_status": Machinery.Status.AVAILABLE,
        }
        data.update(overrides)
        return data

    def test_owner_can_register_machinery(self):
        self.client.force_login(self.owner)
        resp = self.client.post(reverse("machinery:create"), self.payload())
        self.assertRedirects(resp, reverse("machinery:owner_list"))
        machinery = Machinery.objects.get(registration_number="TEST-REG-001")
        self.assertEqual(machinery.owner, self.owner.owner_profile)
        self.assertTrue(machinery.machinery_id.startswith("RAB-"))
        self.assertEqual(machinery.daily_price, Decimal("50000.00"))
        self.assertTrue(machinery.has_location())
        # Price history starts with the first price.
        self.assertTrue(RentalPrice.objects.filter(machinery=machinery).exists())

    def test_only_owners_can_open_registration_page(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("machinery:create")).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("machinery:create")).status_code, 200)

    def test_negative_price_is_rejected(self):
        self.client.force_login(self.owner)
        resp = self.client.post(reverse("machinery:create"), self.payload(daily_price="-100"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("daily_price", resp.context["form"].errors)
        self.assertFalse(Machinery.objects.filter(registration_number="TEST-REG-001").exists())

    def test_district_must_belong_to_province(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("machinery:create"), self.payload(province="Kigali City", district="Kayonza")
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("district", resp.context["form"].errors)

    def test_owner_can_edit_own_machinery_and_price_history_grows(self):
        machinery = make_machinery(self.owner)
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("machinery:edit", args=[machinery.pk]),
            self.payload(
                name="Updated Tractor",
                registration_number=machinery.registration_number,
                daily_price="60000",
                weekly_price="300000",
            ),
        )
        self.assertRedirects(resp, reverse("machinery:owner_list"))
        machinery.refresh_from_db()
        self.assertEqual(machinery.name, "Updated Tractor")
        self.assertEqual(machinery.daily_price, Decimal("60000.00"))
        self.assertEqual(machinery.price_history.count(), 1)

    def test_owner_cannot_edit_another_owners_machinery(self):
        machinery = make_machinery(self.other_owner)
        self.client.force_login(self.owner)
        resp = self.client.get(reverse("machinery:edit", args=[machinery.pk]))
        self.assertEqual(resp.status_code, 403)
        resp = self.client.post(
            reverse("machinery:edit", args=[machinery.pk]),
            self.payload(name="Hijacked", registration_number=machinery.registration_number),
        )
        self.assertEqual(resp.status_code, 403)
        machinery.refresh_from_db()
        self.assertNotEqual(machinery.name, "Hijacked")

    def test_owner_cannot_toggle_another_owners_machinery(self):
        machinery = make_machinery(self.other_owner, is_available=True)
        self.client.force_login(self.owner)
        resp = self.client.post(reverse("machinery:toggle_availability", args=[machinery.pk]))
        self.assertEqual(resp.status_code, 403)
        machinery.refresh_from_db()
        self.assertTrue(machinery.is_available)

    def test_blocked_machinery_cannot_be_offered(self):
        machinery = make_machinery(
            self.owner,
            operational_status=Machinery.Status.MALFUNCTIONING,
            is_available=False,
        )
        self.assertFalse(machinery.is_available)
        self.assertFalse(machinery.is_bookable)
        self.client.force_login(self.owner)
        self.client.post(reverse("machinery:toggle_availability", args=[machinery.pk]))
        machinery.refresh_from_db()
        self.assertFalse(machinery.is_available)
        self.assertFalse(machinery.is_bookable)

    def test_save_forces_blocked_status_to_not_available(self):
        machinery = make_machinery(self.owner)
        machinery.operational_status = Machinery.Status.UNDER_MAINTENANCE
        machinery.is_available = True
        machinery.save()
        self.assertFalse(machinery.is_available)

    def test_public_list_shows_only_bookable_machinery(self):
        shown = make_machinery(self.owner, name="Visible Tractor")
        make_machinery(self.owner, name="Hidden Tractor", is_available=False)
        make_machinery(
            self.owner, name="Broken Tractor",
            operational_status=Machinery.Status.MALFUNCTIONING, is_available=False,
        )
        resp = self.client.get(reverse("machinery:list"))
        self.assertContains(resp, "Visible Tractor")
        self.assertNotContains(resp, "Hidden Tractor")
        self.assertNotContains(resp, "Broken Tractor")

    def test_detail_of_unavailable_machinery_is_hidden_from_public(self):
        machinery = make_machinery(self.owner, is_available=False)
        resp = self.client.get(reverse("machinery:detail", args=[machinery.pk]))
        self.assertEqual(resp.status_code, 404)
        # The owner and RAB can still see it.
        self.client.force_login(self.owner)
        self.assertEqual(
            self.client.get(reverse("machinery:detail", args=[machinery.pk])).status_code, 200
        )
        self.client.force_login(make_rab("rabx"))
        self.assertEqual(
            self.client.get(reverse("machinery:detail", args=[machinery.pk])).status_code, 200
        )

    def test_only_owner_machinery_list_shows_own_records(self):
        make_machinery(self.owner, name="Own Tractor")
        make_machinery(self.other_owner, name="Other Tractor")
        self.client.force_login(self.owner)
        resp = self.client.get(reverse("machinery:owner_list"))
        self.assertContains(resp, "Own Tractor")
        self.assertNotContains(resp, "Other Tractor")


class DistanceAndNearbyTests(TestCase):
    def test_haversine_same_point_is_zero(self):
        self.assertEqual(haversine_km(-1.9441, 30.0619, -1.9441, 30.0619), 0.0)

    def test_haversine_one_degree_of_latitude(self):
        # One degree of latitude is about 111.19 km.
        distance = haversine_km(0, 0, 1, 0)
        self.assertAlmostEqual(distance, 111.19, delta=0.2)

    def test_haversine_known_city_distance(self):
        # Straight-line distance between the Kigali and Huye reference points is about 81 km.
        distance = haversine_km(-1.9441, 30.0619, -2.5967, 29.7394)
        self.assertAlmostEqual(distance, 80.9, delta=2.0)

    def test_nearby_orders_by_distance_and_skips_unavailable(self):
        owner = make_owner("near_owner")
        near = make_machinery(owner, name="Near", latitude=Decimal("-1.950000"), longitude=Decimal("30.060000"))
        far = make_machinery(owner, name="Far", latitude=Decimal("-2.600000"), longitude=Decimal("29.740000"))
        make_machinery(owner, name="NoCoords", latitude=None, longitude=None)
        make_machinery(owner, name="Off", is_available=False)
        make_machinery(
            owner, name="UnderRepair",
            operational_status=Machinery.Status.UNDER_MAINTENANCE, is_available=False,
        )
        results = nearby_machinery(-1.9441, 30.0619)
        names = [item["machinery"].name for item in results]
        self.assertEqual(names, ["Near", "Far"])
        self.assertLess(results[0]["distance_km"], results[1]["distance_km"])
        self.assertEqual(results[0]["machinery"], near)

    def test_nearby_radius_and_filters(self):
        owner = make_owner("near_owner2")
        make_machinery(owner, name="NearTractor", machinery_type=Machinery.Type.TRACTOR)
        make_machinery(owner, name="NearTiller", machinery_type=Machinery.Type.POWER_TILLER)
        make_machinery(owner, name="Pricey", daily_price=Decimal("999999.00"))
        make_machinery(
            owner, name="Distant", latitude=Decimal("-2.596700"), longitude=Decimal("29.739400")
        )
        results = nearby_machinery(-1.8833, 30.6167, radius_km=5)
        names = {item["machinery"].name for item in results}
        self.assertIn("NearTractor", names)
        self.assertIn("NearTiller", names)
        self.assertNotIn("Distant", names)
        cheap = nearby_machinery(-1.8833, 30.6167, max_daily_price=100000)
        self.assertNotIn("Pricey", {item["machinery"].name for item in cheap})
        tillers = nearby_machinery(-1.8833, 30.6167, machinery_type=Machinery.Type.POWER_TILLER)
        self.assertEqual([i["machinery"].name for i in tillers], ["NearTiller"])

    def test_bookable_queryset_excludes_open_maintenance(self):
        owner = make_owner("maint_owner")
        machine = make_machinery(owner)
        self.assertIn(machine, bookable_machinery())
        machine.maintenance_records.create(reported_by=owner, title="Broken", description="Test")
        self.assertNotIn(machine, bookable_machinery())
