from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from bookings.models import Booking
from bookings.services import BookingError, create_booking
from machinery.models import Machinery
from maintenance.models import MaintenanceRecord
from maintenance.services import report_maintenance, update_maintenance_status
from rab_machinery_system.test_helpers import make_customer, make_machinery, make_owner, make_rab


class MaintenanceServiceTests(TestCase):
    def setUp(self):
        self.owner = make_owner("mt_owner")
        self.other_owner = make_owner("mt_owner2")
        self.customer = make_customer("mt_customer")
        self.machinery = make_machinery(self.owner)

    def test_report_sets_machine_malfunctioning_and_not_offered(self):
        record = report_maintenance(self.machinery, self.owner, "Engine noise", "Loud noise from engine")
        self.machinery.refresh_from_db()
        self.assertEqual(record.status, MaintenanceRecord.Status.REPORTED)
        self.assertEqual(record.reported_by, self.owner)
        self.assertEqual(self.machinery.operational_status, Machinery.Status.MALFUNCTIONING)
        self.assertFalse(self.machinery.is_available)
        self.assertFalse(self.machinery.is_bookable)

    def test_malfunctioning_machine_cannot_be_booked(self):
        report_maintenance(self.machinery, self.owner, "Broken gearbox", "Gearbox failure")
        with self.assertRaises(BookingError):
            create_booking(
                self.machinery.pk,
                self.customer.customer_profile,
                Booking.RentalType.DAILY,
                timezone.now() + timedelta(days=1),
                timezone.now() + timedelta(days=3),
            )

    def test_under_repair_then_resolved_returns_machine_to_service(self):
        record = report_maintenance(self.machinery, self.owner, "Broken gearbox", "Gearbox failure")
        update_maintenance_status(record, MaintenanceRecord.Status.UNDER_REPAIR, "At workshop")
        self.machinery.refresh_from_db()
        record.refresh_from_db()
        self.assertEqual(record.status, MaintenanceRecord.Status.UNDER_REPAIR)
        self.assertEqual(self.machinery.operational_status, Machinery.Status.UNDER_MAINTENANCE)
        self.assertFalse(self.machinery.is_available)

        update_maintenance_status(record, MaintenanceRecord.Status.RESOLVED, "Gearbox replaced")
        self.machinery.refresh_from_db()
        record.refresh_from_db()
        self.assertEqual(record.status, MaintenanceRecord.Status.RESOLVED)
        self.assertIsNotNone(record.resolved_at)
        self.assertEqual(record.resolution_notes, "Gearbox replaced")
        self.assertEqual(self.machinery.operational_status, Machinery.Status.AVAILABLE)
        self.assertTrue(self.machinery.is_available)
        self.assertTrue(self.machinery.is_bookable)

    def test_resolved_record_cannot_be_reopened(self):
        record = report_maintenance(self.machinery, self.owner, "Issue", "Details")
        update_maintenance_status(record, MaintenanceRecord.Status.RESOLVED, "Fixed")
        with self.assertRaises(ValueError):
            update_maintenance_status(record, MaintenanceRecord.Status.UNDER_REPAIR, "Again")

    def test_second_open_record_keeps_machine_out_of_service(self):
        first = report_maintenance(self.machinery, self.owner, "Issue 1", "Details")
        second = report_maintenance(self.machinery, self.owner, "Issue 2", "Details")
        update_maintenance_status(first, MaintenanceRecord.Status.RESOLVED, "Fixed")
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.operational_status, Machinery.Status.MALFUNCTIONING)
        self.assertFalse(self.machinery.is_bookable)
        update_maintenance_status(second, MaintenanceRecord.Status.RESOLVED, "Fixed")
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.operational_status, Machinery.Status.AVAILABLE)

    def test_invalid_status_raises(self):
        record = report_maintenance(self.machinery, self.owner, "Issue", "Details")
        with self.assertRaises(ValueError):
            update_maintenance_status(record, "not_a_status")


class MaintenanceViewTests(TestCase):
    def setUp(self):
        self.owner = make_owner("mv_owner")
        self.other_owner = make_owner("mv_owner2")
        self.customer = make_customer("mv_customer")
        self.machinery = make_machinery(self.owner)
        self.other_machinery = make_machinery(self.other_owner)

    def test_owner_reports_problem_through_web(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("maintenance:create"),
            {"machinery": self.machinery.pk, "title": "Flat tyre", "description": "Rear tyre flat"},
        )
        self.assertRedirects(resp, reverse("maintenance:list"))
        record = MaintenanceRecord.objects.get(machinery=self.machinery)
        self.assertEqual(record.title, "Flat tyre")
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.operational_status, Machinery.Status.MALFUNCTIONING)

    def test_owner_cannot_report_for_other_owners_machine(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("maintenance:create"),
            {"machinery": self.other_machinery.pk, "title": "Fake", "description": "Not mine"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(MaintenanceRecord.objects.filter(machinery=self.other_machinery).exists())

    def test_owner_updates_record_through_web(self):
        record = report_maintenance(self.machinery, self.owner, "Oil leak", "Leak under engine")
        self.client.force_login(self.owner)
        resp = self.client.post(
            reverse("maintenance:update", args=[record.pk]),
            {"status": "resolved", "resolution_notes": "Seal replaced"},
        )
        self.assertRedirects(resp, reverse("maintenance:list"))
        record.refresh_from_db()
        self.assertEqual(record.status, MaintenanceRecord.Status.RESOLVED)
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.operational_status, Machinery.Status.AVAILABLE)

    def test_other_owner_cannot_update_record(self):
        record = report_maintenance(self.machinery, self.owner, "Oil leak", "Leak")
        self.client.force_login(self.other_owner)
        resp = self.client.post(
            reverse("maintenance:update", args=[record.pk]),
            {"status": "resolved", "resolution_notes": "Hijack"},
        )
        self.assertEqual(resp.status_code, 403)
        record.refresh_from_db()
        self.assertEqual(record.status, MaintenanceRecord.Status.REPORTED)

    def test_owner_cannot_offer_machine_while_maintenance_is_open(self):
        report_maintenance(self.machinery, self.owner, "Oil leak", "Leak")
        self.client.force_login(self.owner)
        self.client.post(reverse("machinery:toggle_availability", args=[self.machinery.pk]))
        self.machinery.refresh_from_db()
        self.assertFalse(self.machinery.is_available)
        # Editing the form to set available is refused as well.
        resp = self.client.post(
            reverse("machinery:edit", args=[self.machinery.pk]),
            {
                "name": self.machinery.name,
                "category": self.machinery.category_id,
                "machinery_type": self.machinery.machinery_type,
                "registration_number": self.machinery.registration_number,
                "province": self.machinery.province,
                "district": self.machinery.district,
                "sector": self.machinery.sector,
                "cell": self.machinery.cell,
                "daily_price": "40000",
                "weekly_price": "220000",
                "is_available": "on",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("is_available", resp.context["form"].errors)
        self.machinery.refresh_from_db()
        self.assertFalse(self.machinery.is_available)

    def test_rab_can_monitor_maintenance(self):
        report_maintenance(self.machinery, self.owner, "RAB test issue", "Details")
        rab = make_rab("mt_rab")
        self.client.force_login(rab)
        resp = self.client.get(reverse("dashboard:rab_maintenance"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "RAB test issue")
