from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking
from bookings.services import (
    BookingError,
    accept_booking,
    cancel_booking,
    complete_booking,
    create_booking,
    reject_booking,
    start_booking,
)
from machinery.models import Machinery
from rab_machinery_system.test_helpers import make_customer, make_machinery, make_owner


class BookingServiceTests(TestCase):
    def setUp(self):
        self.owner = make_owner("b_owner")
        self.other_owner = make_owner("b_other")
        self.customer = make_customer("b_customer")
        self.other_customer = make_customer("b_customer2")
        self.machinery = make_machinery(self.owner)
        self.now = timezone.now()
        self.start = self.now + timedelta(days=2)
        self.end = self.start + timedelta(days=3)

    def book(self, start=None, end=None, rental_type=Booking.RentalType.DAILY, machinery=None, customer=None):
        return create_booking(
            (machinery or self.machinery).pk,
            (customer or self.customer).customer_profile,
            rental_type,
            start or self.start,
            end or self.end,
        )

    def test_daily_booking_cost_and_snapshot(self):
        booking = self.book()
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(booking.total_amount, Decimal("120000.00"))  # 3 days x 40000
        self.assertEqual(booking.daily_price, Decimal("40000.00"))
        self.assertEqual(booking.weekly_price, Decimal("220000.00"))
        self.assertEqual(booking.status_logs.count(), 1)
        self.assertTrue(booking.booking_id.startswith("BK-"))

    def test_weekly_booking_cost_rounds_up_to_weeks(self):
        start = self.now + timedelta(days=1)
        end = start + timedelta(days=8)  # 8 days = 2 started weeks
        booking = self.book(start=start, end=end, rental_type=Booking.RentalType.WEEKLY)
        self.assertEqual(booking.total_amount, Decimal("440000.00"))

    def test_historical_booking_keeps_original_price(self):
        booking = self.book()
        self.machinery.daily_price = Decimal("99000.00")
        self.machinery.weekly_price = Decimal("550000.00")
        self.machinery.save()
        booking.refresh_from_db()
        self.assertEqual(booking.daily_price, Decimal("40000.00"))
        self.assertEqual(booking.total_amount, Decimal("120000.00"))

    def test_invalid_dates_are_rejected(self):
        with self.assertRaises(BookingError):
            self.book(start=self.start, end=self.start)
        with self.assertRaises(BookingError):
            self.book(start=self.start, end=self.start - timedelta(hours=1))

    def test_past_start_date_is_rejected(self):
        with self.assertRaises(BookingError):
            self.book(start=self.now - timedelta(days=1), end=self.end)

    def test_unavailable_machinery_cannot_be_booked(self):
        self.machinery.is_available = False
        self.machinery.save()
        with self.assertRaises(BookingError):
            self.book()

    def test_malfunctioning_machinery_cannot_be_booked(self):
        self.machinery.operational_status = Machinery.Status.MALFUNCTIONING
        self.machinery.is_available = True
        self.machinery.save()
        with self.assertRaises(BookingError):
            self.book()

    def test_working_machinery_can_be_booked_for_future_dates(self):
        self.machinery.operational_status = Machinery.Status.WORKING
        self.machinery.is_available = True
        self.machinery.save()
        booking = self.book()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_working_machinery_blocks_overlapping_dates(self):
        self.machinery.operational_status = Machinery.Status.WORKING
        self.machinery.is_available = True
        self.machinery.save()
        first = self.book()
        accept_booking(first, self.owner)
        with self.assertRaises(BookingError):
            self.book(start=self.start + timedelta(days=1), end=self.end + timedelta(days=1))

    def test_overlapping_pending_booking_does_not_block(self):
        self.book()
        second = self.book(customer=self.other_customer)
        self.assertEqual(second.status, Booking.Status.PENDING)

    def test_overlapping_confirmed_booking_is_prevented(self):
        first = self.book()
        accept_booking(first, self.owner)
        # A request that overlaps the confirmed booking is refused.
        with self.assertRaises(BookingError):
            self.book(start=self.start + timedelta(days=1), end=self.end + timedelta(days=1))
        # A request that starts exactly at the end is allowed.
        later = self.book(start=self.end, end=self.end + timedelta(days=1))
        self.assertEqual(later.status, Booking.Status.PENDING)

    def test_accept_rechecks_overlap(self):
        first = self.book(customer=self.other_customer)
        second = self.book()
        accept_booking(first, self.owner)
        with self.assertRaises(BookingError):
            accept_booking(second, self.owner)
        second.refresh_from_db()
        self.assertEqual(second.status, Booking.Status.PENDING)

    def test_accept_booking_sets_confirmed_and_books_machine(self):
        booking = self.book()
        accept_booking(booking, self.owner)
        booking.refresh_from_db()
        self.machinery.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(self.machinery.operational_status, Machinery.Status.BOOKED)
        self.assertEqual(booking.status_logs.count(), 2)
        with self.assertRaises(BookingError):
            accept_booking(booking, self.owner)

    def test_reject_booking(self):
        booking = self.book()
        reject_booking(booking, self.owner, "Machine reserved for another farmer")
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REJECTED)
        self.assertEqual(booking.rejection_reason, "Machine reserved for another farmer")
        self.machinery.refresh_from_db()
        self.assertEqual(self.machinery.operational_status, Machinery.Status.AVAILABLE)

    def test_reject_only_pending(self):
        booking = self.book()
        accept_booking(booking, self.owner)
        with self.assertRaises(BookingError):
            reject_booking(booking, self.owner, "Too late")

    def test_customer_can_cancel_confirmed_booking(self):
        booking = self.book()
        accept_booking(booking, self.owner)
        cancel_booking(booking, self.customer)
        booking.refresh_from_db()
        self.machinery.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.machinery.operational_status, Machinery.Status.AVAILABLE)

    def test_other_customer_cannot_cancel(self):
        booking = self.book()
        with self.assertRaises(PermissionError):
            cancel_booking(booking, self.other_customer)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_ongoing_booking_cannot_be_cancelled(self):
        booking = self.book(start=self.now + timedelta(seconds=1), end=self.now + timedelta(days=3))
        accept_booking(booking, self.owner)
        start_booking(booking, self.owner)
        with self.assertRaises(BookingError):
            cancel_booking(booking, self.customer)

    def test_start_and_complete_flow(self):
        today = timezone.now()
        booking = self.book(start=today + timedelta(hours=1), end=today + timedelta(days=3))
        accept_booking(booking, self.owner)
        # Cannot start before the rental period starts.
        with self.assertRaises(BookingError):
            start_booking(booking, self.owner)
        Booking.objects.filter(pk=booking.pk).update(start_date=today - timedelta(minutes=1))
        booking.refresh_from_db()
        start_booking(booking, self.owner)
        booking.refresh_from_db()
        self.machinery.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.ONGOING)
        self.assertEqual(self.machinery.operational_status, Machinery.Status.WORKING)
        complete_booking(booking, self.owner)
        booking.refresh_from_db()
        self.machinery.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.COMPLETED)
        self.assertEqual(self.machinery.operational_status, Machinery.Status.AVAILABLE)
        with self.assertRaises(BookingError):
            complete_booking(booking, self.owner)


class BookingViewTests(TestCase):
    def setUp(self):
        self.owner = make_owner("v_owner")
        self.other_owner = make_owner("v_owner2")
        self.customer = make_customer("v_customer")
        self.other_customer = make_customer("v_customer2")
        self.machinery = make_machinery(self.owner)
        self.start = timezone.localtime(timezone.now() + timedelta(days=2))
        self.end = timezone.localtime(timezone.now() + timedelta(days=4))

    def test_customer_books_through_web_form(self):
        self.client.force_login(self.customer)
        resp = self.client.post(
            reverse("bookings:create", args=[self.machinery.pk]),
            {
                "rental_type": "daily",
                "start_date": self.start.strftime("%Y-%m-%dT%H:%M"),
                "end_date": self.end.strftime("%Y-%m-%dT%H:%M"),
                "note": "Please deliver in the morning",
            },
        )
        self.assertRedirects(resp, reverse("bookings:my_bookings"))
        booking = Booking.objects.get(machinery=self.machinery)
        self.assertEqual(booking.customer, self.customer.customer_profile)
        self.assertEqual(booking.total_amount, Decimal("80000.00"))
        self.assertEqual(booking.note, "Please deliver in the morning")

    def test_web_form_rejects_end_before_start(self):
        self.client.force_login(self.customer)
        resp = self.client.post(
            reverse("bookings:create", args=[self.machinery.pk]),
            {
                "rental_type": "daily",
                "start_date": self.end.strftime("%Y-%m-%dT%H:%M"),
                "end_date": self.start.strftime("%Y-%m-%dT%H:%M"),
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("end_date", resp.context["form"].errors)
        self.assertFalse(Booking.objects.exists())

    def test_owner_can_accept_reject_and_other_owner_cannot(self):
        booking = create_booking(
            self.machinery.pk, self.customer.customer_profile, Booking.RentalType.DAILY,
            self.start, self.end,
        )
        # Another owner cannot accept.
        self.client.force_login(self.other_owner)
        resp = self.client.post(reverse("bookings:accept", args=[booking.pk]))
        self.assertEqual(resp.status_code, 403)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

        # The machine owner accepts.
        self.client.force_login(self.owner)
        resp = self.client.post(reverse("bookings:accept", args=[booking.pk]))
        self.assertEqual(resp.status_code, 302)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)

        # Rejecting a confirmed booking is refused with a message.
        resp = self.client.post(reverse("bookings:reject", args=[booking.pk]), {"reason": "no"})
        self.assertEqual(resp.status_code, 302)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)

    def test_reject_through_web(self):
        booking = create_booking(
            self.machinery.pk, self.customer.customer_profile, Booking.RentalType.DAILY,
            self.start, self.end,
        )
        self.client.force_login(self.owner)
        self.client.post(reverse("bookings:reject", args=[booking.pk]), {"reason": "Busy"})
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REJECTED)
        self.assertEqual(booking.rejection_reason, "Busy")

    def test_other_customer_cannot_cancel_or_view(self):
        booking = create_booking(
            self.machinery.pk, self.customer.customer_profile, Booking.RentalType.DAILY,
            self.start, self.end,
        )
        self.client.force_login(self.other_customer)
        resp = self.client.post(reverse("bookings:cancel", args=[booking.pk]))
        self.assertEqual(resp.status_code, 403)
        resp = self.client.get(reverse("bookings:detail", args=[booking.pk]))
        self.assertEqual(resp.status_code, 403)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_owner_cannot_book_own_machinery(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse("bookings:create", args=[self.machinery.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_my_bookings_shows_only_own_bookings(self):
        create_booking(
            self.machinery.pk, self.customer.customer_profile, Booking.RentalType.DAILY,
            self.start, self.end,
        )
        self.client.force_login(self.other_customer)
        resp = self.client.get(reverse("bookings:my_bookings"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["page_obj"]), 0)
        self.client.force_login(self.customer)
        resp = self.client.get(reverse("bookings:my_bookings"))
        self.assertEqual(len(resp.context["page_obj"]), 1)
