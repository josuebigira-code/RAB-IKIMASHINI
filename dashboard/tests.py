import csv
import io
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking
from bookings.services import create_booking
from machinery.models import Machinery
from maintenance.services import report_maintenance
from rab_machinery_system.test_helpers import make_customer, make_machinery, make_owner, make_rab


class PublicPageTests(TestCase):
    def test_home_and_about_pages(self):
        owner = make_owner("home_owner")
        make_machinery(owner, name="Home Page Tractor")
        self.assertEqual(self.client.get(reverse("dashboard:landing")).status_code, 200)
        resp = self.client.get(reverse("dashboard:landing"))
        self.assertContains(resp, "Home Page Tractor")
        self.assertEqual(self.client.get(reverse("dashboard:about")).status_code, 200)
        self.assertEqual(self.client.get(reverse("machinery:list")).status_code, 200)

    def test_dashboard_home_redirects_by_role(self):
        self.client.force_login(make_customer("dh_cust"))
        self.assertRedirects(self.client.get(reverse("dashboard:home")), reverse("dashboard:customer"))
        self.client.force_login(make_owner("dh_owner"))
        self.assertRedirects(self.client.get(reverse("dashboard:home")), reverse("dashboard:owner"))
        self.client.force_login(make_rab("dh_rab"))
        self.assertRedirects(self.client.get(reverse("dashboard:home")), reverse("dashboard:rab"))


class RabDashboardTests(TestCase):
    def setUp(self):
        self.rab = make_rab("dash_rab")
        self.owner = make_owner("dash_owner")
        self.customer = make_customer("dash_customer")
        self.tractor = make_machinery(self.owner, name="Dash Tractor", district="Kayonza")
        self.tiller = make_machinery(
            self.owner, name="Dash Tiller", district="Musanze", province="Northern",
            machinery_type=Machinery.Type.POWER_TILLER,
        )
        self.hidden = make_machinery(self.owner, name="Dash Hidden", is_available=False)

    def test_dashboard_statistics_come_from_database(self):
        report_maintenance(self.tiller, self.owner, "Dash breakdown", "Details")
        self.client.force_login(self.rab)
        resp = self.client.get(reverse("dashboard:rab"))
        self.assertEqual(resp.status_code, 200)
        stats = resp.context["stats"]
        self.assertEqual(stats["total_machinery"], 3)
        self.assertEqual(stats["total_owners"], 1)
        self.assertEqual(stats["total_customers"], 1)
        self.assertEqual(stats["malfunctioning"], 1)
        # Only the tractor is bookable: the tiller is malfunctioning and the hidden one is not offered.
        self.assertEqual(stats["available_machinery"], 1)
        district_names = [row["district"] for row in stats["by_district"]]
        self.assertIn("Kayonza", district_names)
        self.assertIn("Musanze", district_names)

    def test_rab_pages_are_admin_only(self):
        pages = [
            reverse("dashboard:rab"),
            reverse("dashboard:rab_machinery"),
            reverse("dashboard:rab_status"),
            reverse("dashboard:rab_owners"),
            reverse("dashboard:rab_map"),
            reverse("dashboard:rab_maintenance"),
            reverse("dashboard:rab_bookings"),
            reverse("dashboard:rab_reports"),
            reverse("dashboard:rab_reports_csv") + "?type=machinery",
        ]
        for url in pages:
            self.assertEqual(self.client.get(url).status_code, 302)  # anonymous -> login
            self.client.force_login(self.customer)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.force_login(self.owner)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.logout()

    def test_rab_machinery_filters(self):
        self.client.force_login(self.rab)
        resp = self.client.get(reverse("dashboard:rab_machinery") + "?district=Musanze")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Dash Tiller")
        self.assertNotContains(resp, "Dash Tractor")
        resp = self.client.get(reverse("dashboard:rab_machinery") + "?q=Dash Tractor")
        self.assertContains(resp, "Dash Tractor")
        self.assertNotContains(resp, "Dash Tiller")

    def test_rab_sees_all_machinery_on_map_data(self):
        self.client.force_login(self.rab)
        resp = self.client.get(reverse("dashboard:rab_map"))
        self.assertEqual(resp.status_code, 200)
        ids = {p["name"] for p in resp.context["points"]}
        self.assertEqual(ids, {"Dash Tractor", "Dash Tiller", "Dash Hidden"})

    def test_rab_owners_page(self):
        self.client.force_login(self.rab)
        resp = self.client.get(reverse("dashboard:rab_owners"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, self.owner.profile.full_name)

    def test_rab_reports_page(self):
        self.client.force_login(self.rab)
        resp = self.client.get(reverse("dashboard:rab_reports"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["machinery_total"], 3)

    def test_csv_exports(self):
        start = timezone.now() + timedelta(days=1)
        booking = create_booking(
            self.tractor.pk, self.customer.customer_profile, Booking.RentalType.DAILY,
            start, start + timedelta(days=2),
        )
        report_maintenance(self.tiller, self.owner, "CSV breakdown", "Details")
        self.client.force_login(self.rab)

        resp = self.client.get(reverse("dashboard:rab_reports_csv") + "?type=machinery")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "text/csv")
        self.assertIn("attachment;", resp["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(resp.content.decode())))
        self.assertEqual(rows[0][0], "Machinery ID")
        self.assertEqual(len(rows), 4)  # header + 3 machines
        self.assertTrue(any(self.tractor.machinery_id in row for row in rows))

        for report_type, header in [
            ("owners", "Full name"),
            ("bookings", "Booking ID"),
            ("maintenance", "Machinery ID"),
        ]:
            resp = self.client.get(reverse("dashboard:rab_reports_csv") + f"?type={report_type}")
            self.assertEqual(resp.status_code, 200)
            rows = list(csv.reader(io.StringIO(resp.content.decode())))
            self.assertEqual(rows[0][0], header)
            self.assertEqual(len(rows), 2)  # header + 1 row

        resp = self.client.get(reverse("dashboard:rab_reports_csv") + "?type=bookings")
        rows = list(csv.reader(io.StringIO(resp.content.decode())))
        self.assertIn(booking.booking_id, rows[1])

        resp = self.client.get(reverse("dashboard:rab_reports_csv") + "?type=unknown")
        self.assertEqual(resp.status_code, 400)

    def test_csv_date_range_filter(self):
        self.client.force_login(self.rab)
        yesterday = (timezone.localtime() - timedelta(days=1)).strftime("%Y-%m-%d")
        tomorrow = (timezone.localtime() + timedelta(days=1)).strftime("%Y-%m-%d")
        # Range in the future excludes today's machinery.
        future = (timezone.localtime() + timedelta(days=5)).strftime("%Y-%m-%d")
        resp = self.client.get(
            reverse("dashboard:rab_reports_csv") + f"?type=machinery&start={future}&end={tomorrow}"
        )
        rows = list(csv.reader(io.StringIO(resp.content.decode())))
        self.assertEqual(len(rows), 1)  # header only
        resp = self.client.get(
            reverse("dashboard:rab_reports_csv") + f"?type=machinery&start={yesterday}&end={tomorrow}"
        )
        rows = list(csv.reader(io.StringIO(resp.content.decode())))
        self.assertEqual(len(rows), 4)
