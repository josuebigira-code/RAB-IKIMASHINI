"""Database statistics used by the RAB dashboard pages and the REST API."""
from django.db.models import Count, Q

from accounts.models import Customer, MachineryOwner, User
from bookings.models import Booking
from machinery.models import Machinery
from machinery.services import bookable_machinery
from maintenance.models import MaintenanceRecord


def rab_statistics():
    """Nationwide counts computed from the database. No sample or fake values."""
    status_counts = dict(
        Machinery.objects.values_list("operational_status").annotate(c=Count("id"))
    )
    booking_counts = dict(Booking.objects.values_list("status").annotate(c=Count("id")))

    by_district = list(
        Machinery.objects.values("district").annotate(count=Count("id")).order_by("-count", "district")
    )
    by_province = list(
        Machinery.objects.values("province").annotate(count=Count("id")).order_by("-count", "province")
    )
    by_type = list(
        Machinery.objects.values("machinery_type").annotate(count=Count("id")).order_by("-count")
    )
    type_labels = dict(Machinery.Type.choices)
    for row in by_type:
        row["label"] = type_labels.get(row["machinery_type"], row["machinery_type"])

    total_machinery = Machinery.objects.count()
    with_location = Machinery.objects.filter(latitude__isnull=False, longitude__isnull=False).count()

    return {
        "total_machinery": total_machinery,
        "total_owners": MachineryOwner.objects.count(),
        "total_customers": Customer.objects.count(),
        "total_users": User.objects.count(),
        "available_machinery": bookable_machinery().count(),
        "booked_machinery": status_counts.get(Machinery.Status.BOOKED, 0),
        "working_machinery": status_counts.get(Machinery.Status.WORKING, 0),
        "idle_machinery": status_counts.get(Machinery.Status.IDLE, 0),
        "under_maintenance": status_counts.get(Machinery.Status.UNDER_MAINTENANCE, 0),
        "malfunctioning": status_counts.get(Machinery.Status.MALFUNCTIONING, 0),
        "unavailable": status_counts.get(Machinery.Status.UNAVAILABLE, 0),
        "total_bookings": Booking.objects.count(),
        "pending_bookings": booking_counts.get(Booking.Status.PENDING, 0),
        "confirmed_bookings": booking_counts.get(Booking.Status.CONFIRMED, 0),
        "ongoing_bookings": booking_counts.get(Booking.Status.ONGOING, 0),
        "completed_bookings": booking_counts.get(Booking.Status.COMPLETED, 0),
        "open_maintenance": MaintenanceRecord.objects.exclude(status="resolved").count(),
        "machinery_with_location": with_location,
        "by_district": by_district,
        "by_province": by_province,
        "by_type": by_type,
    }


def owner_statistics(owner):
    """Counts for one machinery owner dashboard."""
    machines = owner.machinery.all()
    from django.db.models import Sum
    bookings = Booking.objects.filter(machinery__owner=owner)
    income_total = bookings.filter(status=Booking.Status.COMPLETED).aggregate(t=Sum("total_amount"))["t"] or 0
    return {
        "total_machinery": machines.count(),
        "available_machinery": sum(1 for m in machines if m.is_bookable),
        "pending_requests": bookings.filter(status=Booking.Status.PENDING).count(),
        "confirmed_bookings": bookings.filter(status=Booking.Status.CONFIRMED).count(),
        "ongoing_bookings": bookings.filter(status=Booking.Status.ONGOING).count(),
        "completed_bookings": bookings.filter(status=Booking.Status.COMPLETED).count(),
        "open_maintenance": MaintenanceRecord.objects.filter(
            machinery__owner=owner
        ).exclude(status="resolved").count(),
        "machines_with_location": machines.filter(latitude__isnull=False).count(),
        "income_total": income_total,
    }


def customer_statistics(customer):
    """Counts for one customer dashboard."""
    bookings = Booking.objects.filter(customer=customer)
    return {
        "total_bookings": bookings.count(),
        "pending_bookings": bookings.filter(status=Booking.Status.PENDING).count(),
        "confirmed_bookings": bookings.filter(status=Booking.Status.CONFIRMED).count(),
        "ongoing_bookings": bookings.filter(status=Booking.Status.ONGOING).count(),
        "completed_bookings": bookings.filter(status=Booking.Status.COMPLETED).count(),
        "available_machinery": bookable_machinery().count(),
    }
