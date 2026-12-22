"""Booking business rules.

All status changes go through these functions. Critical sections use
database transactions and select_for_update to prevent double booking.
"""
import math
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from machinery.models import Machinery

from .models import Booking, BookingStatusLog

GRACE = timezone.timedelta(minutes=2)


class BookingError(Exception):
    """Raised when a booking action is not allowed."""


def calculate_rental_cost(machinery, rental_type, start, end, land_area_ha=None):
    """Return (days, total_amount) for a rental window.

    Daily rentals charge per started day. Weekly rentals charge per started week.
    """
    if not start or not end:
        raise BookingError("Start date and end date are required.")
    if end <= start:
        raise BookingError("The end date must be after the start date.")
    seconds = (end - start).total_seconds()
    days = max(1, math.ceil(seconds / 86400))
    if rental_type == Booking.RentalType.HOURLY:
        hours = max(1, math.ceil(seconds / 3600))
        price = machinery.hourly_price
        if price is None:
            raise BookingError("This machinery has no hourly price set.")
        total = Decimal(hours) * price
    elif rental_type == Booking.RentalType.DAILY:
        total = Decimal(days) * machinery.daily_price
    elif rental_type == Booking.RentalType.WEEKLY:
        weeks = max(1, math.ceil(days / 7))
        total = Decimal(weeks) * machinery.weekly_price
    elif rental_type == Booking.RentalType.PER_HECTARE:
        area = land_area_ha
        price = machinery.price_per_hectare
        if price is None:
            raise BookingError("This machinery has no per-hectare price set.")
        if area is None:
            raise BookingError("Land area is required for per-hectare rentals.")
        total = Decimal(str(area)) * price
    else:
        raise BookingError("Unsupported rental type.")
    return days, total.quantize(Decimal("0.01"))


def overlapping_bookings(machinery, start, end, exclude_pk=None):
    """Confirmed or ongoing bookings that overlap the given window."""
    qs = Booking.objects.filter(
        machinery=machinery,
        status__in=Booking.BLOCKING_STATUSES,
        start_date__lt=end,
        end_date__gt=start,
    )
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs


def _log(booking, from_status, to_status, user=None, note=""):
    BookingStatusLog.objects.create(
        booking=booking,
        from_status=from_status or "",
        to_status=to_status,
        changed_by=user if getattr(user, "is_authenticated", False) else None,
        note=note[:255],
    )


def _refresh_machinery_after_release(machinery, new_status=None):
    """Set the machine state after a booking ends or is cancelled."""
    if new_status:
        machinery.operational_status = new_status
    else:
        has_ongoing = machinery.bookings.filter(status=Booking.Status.ONGOING).exists()
        has_confirmed = machinery.bookings.filter(status=Booking.Status.CONFIRMED).exists()
        if has_ongoing:
            machinery.operational_status = Machinery.Status.WORKING
        elif has_confirmed:
            machinery.operational_status = Machinery.Status.BOOKED
        elif not machinery.has_open_maintenance():
            if machinery.operational_status in {
                Machinery.Status.BOOKED,
                Machinery.Status.WORKING,
            }:
                machinery.operational_status = Machinery.Status.AVAILABLE
    machinery.save(update_fields=["operational_status", "updated_at"])


@transaction.atomic
def create_booking(machinery_pk, customer, rental_type, start, end, note="", land_location="", land_latitude=None, land_longitude=None, land_area_ha=None):
    """Customer sends a booking request. Creates a PENDING booking."""
    machinery = Machinery.objects.select_for_update().select_related("owner").get(pk=machinery_pk)
    if machinery.has_open_maintenance():
        raise BookingError("This machinery is under maintenance and cannot be booked.")
    if not machinery.is_bookable:
        raise BookingError("This machinery is not available for booking.")
    if machinery.verification_status != "verified":
        raise BookingError("This machinery is not verified by RAB yet.")
    if start < timezone.now() - GRACE:
        raise BookingError("The booking start date cannot be in the past.")
    if end <= start:
        raise BookingError("The end date must be after the start date.")
    if overlapping_bookings(machinery, start, end).exists():
        raise BookingError("This machinery is already booked for the selected dates.")
    _, total = calculate_rental_cost(machinery, rental_type, start, end, land_area_ha=land_area_ha)
    booking = Booking.objects.create(
        machinery=machinery,
        customer=customer,
        rental_type=rental_type,
        start_date=start,
        end_date=end,
        daily_price=machinery.daily_price,
        weekly_price=machinery.weekly_price,
        hourly_price=machinery.hourly_price,
        price_per_hectare=machinery.price_per_hectare,
        total_amount=total,
        status=Booking.Status.PENDING,
        note=note,
        land_location=land_location or "",
        land_latitude=land_latitude,
        land_longitude=land_longitude,
        land_area_ha=land_area_ha,
    )
    _log(booking, "", Booking.Status.PENDING, customer.user, "Booking request created")
    return booking


@transaction.atomic
def accept_booking(booking, user):
    """Owner accepts a pending request. Availability and overlaps are rechecked."""
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status != Booking.Status.PENDING:
        raise BookingError("Only pending bookings can be accepted.")
    machinery = Machinery.objects.select_for_update().get(pk=booking.machinery_id)
    if not machinery.is_bookable or machinery.has_open_maintenance():
        raise BookingError("The machinery is no longer available for booking.")
    if overlapping_bookings(machinery, booking.start_date, booking.end_date, exclude_pk=booking.pk).exists():
        raise BookingError("Another confirmed booking overlaps these dates.")

    previous = booking.status
    booking.status = Booking.Status.CONFIRMED
    booking.status_changed_at = timezone.now()
    booking.save(update_fields=["status", "status_changed_at", "updated_at"])
    _log(booking, previous, booking.status, user, "Accepted by owner")

    if machinery.operational_status in {Machinery.Status.AVAILABLE, Machinery.Status.IDLE}:
        machinery.operational_status = Machinery.Status.BOOKED
        machinery.save(update_fields=["operational_status", "updated_at"])
    return booking


@transaction.atomic
def reject_booking(booking, user, reason=""):
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status != Booking.Status.PENDING:
        raise BookingError("Only pending bookings can be rejected.")
    previous = booking.status
    booking.status = Booking.Status.REJECTED
    booking.rejection_reason = (reason or "").strip()[:255]
    booking.status_changed_at = timezone.now()
    booking.save(update_fields=["status", "rejection_reason", "status_changed_at", "updated_at"])
    _log(booking, previous, booking.status, user, booking.rejection_reason or "Rejected by owner")
    return booking


@transaction.atomic
def cancel_booking(booking, user):
    """Customer, owner of the machine, or RAB can cancel pending/confirmed bookings."""
    booking = Booking.objects.select_for_update().select_related("machinery").get(pk=booking.pk)
    user_obj = user
    is_customer = user_obj.is_customer() and booking.customer.user_id == user_obj.id
    is_owner = user_obj.is_owner() and booking.machinery.owner.user_id == user_obj.id
    is_rab = user_obj.is_rab_admin()
    if not (is_customer or is_owner or is_rab):
        raise PermissionError("You cannot cancel this booking.")
    if booking.status not in {Booking.Status.PENDING, Booking.Status.CONFIRMED}:
        raise BookingError("Only pending or confirmed bookings can be cancelled.")
    previous = booking.status
    booking.status = Booking.Status.CANCELLED
    booking.status_changed_at = timezone.now()
    booking.save(update_fields=["status", "status_changed_at", "updated_at"])
    _log(booking, previous, booking.status, user_obj, "Booking cancelled")
    machinery = Machinery.objects.select_for_update().get(pk=booking.machinery_id)
    _refresh_machinery_after_release(machinery)
    return booking


@transaction.atomic
def start_booking(booking, user):
    """Owner marks a confirmed booking as ongoing (machine starts working)."""
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status != Booking.Status.CONFIRMED:
        raise BookingError("Only confirmed bookings can be started.")
    if timezone.now() < booking.start_date - GRACE:
        raise BookingError("The rental period has not started yet.")
    previous = booking.status
    booking.status = Booking.Status.ONGOING
    booking.status_changed_at = timezone.now()
    booking.save(update_fields=["status", "status_changed_at", "updated_at"])
    _log(booking, previous, booking.status, user)
    machinery = Machinery.objects.select_for_update().get(pk=booking.machinery_id)
    machinery.operational_status = Machinery.Status.WORKING
    machinery.save(update_fields=["operational_status", "updated_at"])
    return booking


@transaction.atomic
def complete_booking(booking, user):
    """Owner marks an ongoing rental as completed."""
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status != Booking.Status.ONGOING:
        raise BookingError("Only ongoing bookings can be completed.")
    previous = booking.status
    booking.status = Booking.Status.COMPLETED
    booking.status_changed_at = timezone.now()
    booking.save(update_fields=["status", "status_changed_at", "updated_at"])
    _log(booking, previous, booking.status, user)
    machinery = Machinery.objects.select_for_update().get(pk=booking.machinery_id)
    _refresh_machinery_after_release(machinery)
    return booking
