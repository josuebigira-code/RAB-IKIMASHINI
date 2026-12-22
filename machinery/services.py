"""Machinery services: distance calculation, nearby search, price history."""
import math

from django.db import transaction
from django.db.models import Q

from .models import Machinery, RentalPrice

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1, lng1, lat2, lng2):
    """Straight-line (great-circle) distance between two points in kilometres.

    This is approximate distance, not road travel distance.
    """
    lat1, lng1, lat2, lng2 = map(float, (lat1, lng1, lat2, lng2))
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def bookable_machinery():
    """QuerySet of machinery that may be offered for new bookings."""
    return (
        Machinery.objects.filter(is_available=True)
        .filter(operational_status__in=Machinery.BOOKABLE_STATUSES)
        .filter(verification_status="verified")
        .exclude(maintenance_records__status__in=["reported", "under_repair"])
        .distinct()
    )


def nearby_machinery(lat, lng, radius_km=None, machinery_type=None, category_id=None, max_daily_price=None, sector=None, date=None):
    """Return bookable machinery with coordinates, ordered by approximate distance.

    Each item is {"machinery": Machinery, "distance_km": float}.
    Machines without stored coordinates are skipped. Optional sector and date filters
    are applied (date removes machines with an overlapping confirmed/ongoing booking).
    """
    qs = bookable_machinery().filter(latitude__isnull=False, longitude__isnull=False)
    if machinery_type:
        qs = qs.filter(machinery_type=machinery_type)
    if category_id:
        qs = qs.filter(category_id=category_id)
    if max_daily_price not in (None, ""):
        qs = qs.filter(daily_price__lte=max_daily_price)
    if sector:
        qs = qs.filter(sector__icontains=sector)
    if date:
        from django.utils import timezone
        from datetime import timedelta
        try:
            day = timezone.datetime.fromisoformat(str(date)).date()
        except ValueError:
            day = None
        if day is not None:
            start = timezone.make_aware(timezone.datetime.combine(day, timezone.datetime.min.time()))
            end = start + timedelta(days=1)
            from bookings.models import Booking
            busy_ids = Booking.objects.filter(
                status__in=Booking.BLOCKING_STATUSES,
                start_date__lt=end,
                end_date__gt=start,
            ).values_list("machinery_id", flat=True)
            qs = qs.exclude(pk__in=busy_ids)

    results = []
    for machine in qs.select_related("owner__user__profile", "category"):
        dist = haversine_km(lat, lng, machine.latitude, machine.longitude)
        if radius_km not in (None, "") and dist > float(radius_km):
            continue
        results.append({"machinery": machine, "distance_km": round(dist, 2)})
    results.sort(key=lambda item: item["distance_km"])
    return results


@transaction.atomic
def record_price_change(machinery, old_daily, old_weekly, user=None):
    """Store a RentalPrice row when the owner changes a price."""
    if machinery.daily_price != old_daily or machinery.weekly_price != old_weekly:
        RentalPrice.objects.create(
            machinery=machinery,
            daily_price=machinery.daily_price,
            weekly_price=machinery.weekly_price,
            set_by=user if getattr(user, "is_authenticated", False) else None,
        )


def machinery_queryset_for_search(
    qs,
    *,
    q="",
    machinery_type="",
    category="",
    province="",
    district="",
    sector="",
    cell="",
    owner="",
    status="",
    max_daily_price="",
    min_daily_price="",
):
    """Apply the shared machinery filters used by RAB, owner and customer pages."""
    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(machinery_id__icontains=q)
            | Q(registration_number__icontains=q)
            | Q(manufacturer__icontains=q)
            | Q(model__icontains=q)
            | Q(owner__user__profile__full_name__icontains=q)
            | Q(owner__organization_name__icontains=q)
        )
    if machinery_type:
        qs = qs.filter(machinery_type=machinery_type)
    if category:
        qs = qs.filter(category_id=category)
    if province:
        qs = qs.filter(province=province)
    if district:
        qs = qs.filter(district=district)
    if sector:
        qs = qs.filter(sector__icontains=sector)
    if cell:
        qs = qs.filter(cell__icontains=cell)
    if owner:
        qs = qs.filter(
            Q(owner__user__username__icontains=owner)
            | Q(owner__user__profile__full_name__icontains=owner)
            | Q(owner__organization_name__icontains=owner)
        )
    if status:
        qs = qs.filter(operational_status=status)
    if max_daily_price not in (None, ""):
        qs = qs.filter(daily_price__lte=max_daily_price)
    if min_daily_price not in (None, ""):
        qs = qs.filter(daily_price__gte=min_daily_price)
    return qs
