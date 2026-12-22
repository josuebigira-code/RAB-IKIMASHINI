import json
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from machinery.models import Machinery
from rab_machinery_system.test_helpers import (
    issue_device,
    make_customer,
    make_machinery,
    make_owner,
    make_rab,
)
from tracking.models import GPSDevice, MachineryLocation
from tracking.services import record_location, validate_coordinates


class CoordinateValidationTests(TestCase):
    def test_valid_coordinates(self):
        lat, lng = validate_coordinates("-1.9441", "30.0619")
        self.assertEqual(float(lat), -1.9441)
        self.assertEqual(float(lng), 30.0619)

    def test_out_of_range_coordinates_raise(self):
        for lat, lng in [("91", "30"), ("-91", "30"), ("1", "181"), ("1", "-181")]:
            with self.assertRaises(ValueError):
                validate_coordinates(lat, lng)

    def test_non_numeric_and_missing_coordinates_raise(self):
        for lat, lng in [("abc", "30"), (None, 30), ("1", ""), ("NaN", "30")]:
            with self.assertRaises(ValueError):
                validate_coordinates(lat, lng)

    def test_record_location_updates_last_known_position(self):
        owner = make_owner("loc_owner")
        machinery = make_machinery(owner)
        location = record_location(
            machinery, "-2.596700", "29.739400",
            source=MachineryLocation.Source.MANUAL, recorded_by=owner,
        )
        machinery.refresh_from_db()
        self.assertEqual(location.source, MachineryLocation.Source.MANUAL)
        self.assertEqual(float(machinery.latitude), -2.5967)
        self.assertEqual(machinery.locations.count(), 1)
        self.assertFalse(location.is_outdated)

    def test_future_timestamp_is_rejected(self):
        owner = make_owner("loc_owner2")
        machinery = make_machinery(owner)
        with self.assertRaises(ValueError):
            record_location(
                machinery, "1", "30",
                source=MachineryLocation.Source.GPS,
                timestamp=timezone.now() + timedelta(hours=1),
            )


class ManualLocationViewTests(TestCase):
    def setUp(self):
        self.owner = make_owner("m_owner")
        self.other_owner = make_owner("m_owner2")
        self.customer = make_customer("m_customer")
        self.machinery = make_machinery(self.owner)

    def test_owner_saves_manual_location(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("tracking:manual_update"),
            {"machinery": self.machinery.pk, "latitude": "-2.000000", "longitude": "29.500000"},
        )
        self.assertRedirects(resp, reverse("tracking:owner_locations"))
        self.assertEqual(self.machinery.locations.count(), 1)
        loc = self.machinery.locations.first()
        self.assertEqual(loc.source, MachineryLocation.Source.MANUAL)
        self.assertEqual(loc.recorded_by, self.owner)
        self.machinery.refresh_from_db()
        self.assertEqual(float(self.machinery.longitude), 29.5)

    def test_invalid_coordinates_are_not_saved(self):
        self.client.force_login(self.owner)
        self.client.post(
            reverse("tracking:manual_update"),
            {"machinery": self.machinery.pk, "latitude": "95", "longitude": "30"},
        )
        self.assertEqual(self.machinery.locations.count(), 0)

    def test_owner_cannot_update_another_owners_machine(self):
        other_machine = make_machinery(self.other_owner)
        self.client.force_login(self.owner)
        self.client.post(
            reverse("tracking:manual_update"),
            {"machinery": other_machine.pk, "latitude": "-2.0", "longitude": "29.5"},
        )
        self.assertEqual(other_machine.locations.count(), 0)

    def test_customer_cannot_open_location_page(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("tracking:owner_locations")).status_code, 403)

    def test_location_history_is_protected(self):
        record_location(self.machinery, "-2.0", "29.5", source=MachineryLocation.Source.MANUAL, recorded_by=self.owner)
        url = reverse("tracking:history", args=[self.machinery.pk])
        self.client.force_login(self.other_owner)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(make_rab("history_rab"))
        self.assertEqual(self.client.get(url).status_code, 200)


class GPSDeviceApiTests(TestCase):
    def setUp(self):
        self.owner = make_owner("gps_owner")
        self.machinery = make_machinery(self.owner)
        self.device, self.raw_key = issue_device(self.machinery)
        self.url = reverse("api_gps_location")
        self.body = {"latitude": -1.950000, "longitude": 30.060000}

    def post_device(self, body=None, device_id=None, key=None):
        headers = {}
        if device_id is not None:
            headers["HTTP_X_GPS_DEVICE_ID"] = device_id
        if key is not None:
            headers["HTTP_X_GPS_DEVICE_KEY"] = key
        return self.client.post(
            self.url, data=json.dumps(body or self.body), content_type="application/json", **headers
        )

    def test_device_credentials_are_not_stored_in_plain_text(self):
        device = GPSDevice.objects.get(pk=self.device.pk)
        self.assertNotIn(self.raw_key, device.key_hash)
        self.assertNotEqual(device.key_hash, self.raw_key)
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.gps_device_id, device.device_id)

    def test_missing_credentials_return_401(self):
        self.assertEqual(self.post_device().status_code, 401)
        self.assertEqual(MachineryLocation.objects.count(), 0)

    def test_wrong_key_returns_401(self):
        resp = self.post_device(device_id=self.device.device_id, key="wrong-key")
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(MachineryLocation.objects.count(), 0)

    def test_unknown_device_returns_401(self):
        resp = self.post_device(device_id="GPS-UNKNOWN", key=self.raw_key)
        self.assertEqual(resp.status_code, 401)

    def test_inactive_device_returns_401(self):
        self.device.is_active = False
        self.device.save()
        resp = self.post_device(device_id=self.device.device_id, key=self.raw_key)
        self.assertEqual(resp.status_code, 401)

    def test_valid_device_update_creates_gps_location(self):
        resp = self.post_device(device_id=self.device.device_id, key=self.raw_key)
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["source"], "gps")
        self.assertEqual(data["gps_device_id"], self.device.device_id)
        self.machinery.refresh_from_db()
        self.device.refresh_from_db()
        self.assertAlmostEqual(float(self.machinery.latitude), -1.95)
        self.assertAlmostEqual(float(self.machinery.longitude), 30.06)
        self.assertIsNotNone(self.device.last_seen)
        self.assertEqual(self.machinery.locations.count(), 1)

    def test_invalid_coordinates_from_device_return_400(self):
        resp = self.post_device(
            body={"latitude": 120, "longitude": 30},
            device_id=self.device.device_id, key=self.raw_key,
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(MachineryLocation.objects.count(), 0)

    def test_device_update_sorted_history_and_outdated_flag(self):
        record_location(self.machinery, "-2.5", "29.0", source=MachineryLocation.Source.MANUAL, recorded_by=self.owner)
        old = self.machinery.locations.first()
        MachineryLocation.objects.filter(pk=old.pk).update(timestamp=timezone.now() - timedelta(hours=30))
        old.refresh_from_db()
        self.assertTrue(old.is_outdated)
        self.assertTrue(self.machinery.location_is_stale())
        self.post_device(device_id=self.device.device_id, key=self.raw_key)
        self.assertFalse(self.machinery.location_is_stale())
