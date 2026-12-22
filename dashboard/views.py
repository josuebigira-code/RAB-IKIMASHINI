import csv
from datetime import datetime, time

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from accounts.decorators import customer_required, owner_required, rab_required
from accounts.models import Customer, MachineryOwner, User
from bookings.models import Booking
from machinery.models import Machinery, MachineryCategory
from machinery.services import bookable_machinery, machinery_queryset_for_search
from maintenance.models import MaintenanceRecord

from .stats import customer_statistics, owner_statistics, rab_statistics


# ---------------------------------------------------------------- public
def home(request):
    """Public home page with real, aggregated platform data."""
    stats = {
        "machinery": bookable_machinery().count(),
        "districts": Machinery.objects.filter(is_available=True)
        .exclude(district="")
        .values("district")
        .distinct()
        .count(),
        "categories": MachineryCategory.objects.filter(is_active=True).count(),
        "owners": MachineryOwner.objects.count(),
    }
    featured = list(
        bookable_machinery()
        .select_related("category", "owner__user__profile")
        .order_by("-registration_date")[:6]
    )
    return render(request, "dashboard/home.html", {"stats": stats, "featured": featured})


def about(request):
    return render(request, "dashboard/about.html")


# ---------------------------------------------------------------- role redirect
@login_required
def dashboard_home(request):
    """Send each logged-in user to the dashboard of their role."""
    user = request.user
    if user.is_rab_admin():
        return redirect("dashboard:rab")
    if user.is_owner():
        return redirect("dashboard:owner")
    return redirect("dashboard:customer")


# ---------------------------------------------------------------- customer
@customer_required
def customer_dashboard(request):
    customer, _ = Customer.objects.get_or_create(user=request.user)
    stats = customer_statistics(customer)
    recent_bookings = (
        Booking.objects.filter(customer=customer)
        .select_related("machinery")
        .order_by("-created_at")[:5]
    )
    categories = MachineryCategory.objects.filter(is_active=True).annotate(
        available_count=Count(
            "machinery",
            filter=Q(
                machinery__is_available=True,
                machinery__operational_status__in=Machinery.BOOKABLE_STATUSES,
            ),
        )
    )
    available = list(
        bookable_machinery().select_related("category").order_by("-registration_date")[:6]
    )
    return render(
        request,
        "dashboard/customer_dashboard.html",
        {
            "stats": stats,
            "recent_bookings": recent_bookings,
            "categories": categories,
            "available": available,
        },
    )


# ---------------------------------------------------------------- owner
@owner_required
def owner_dashboard(request):
    owner, _ = MachineryOwner.objects.get_or_create(user=request.user)
    stats = owner_statistics(owner)
    machines = list(owner.machinery.select_related("category").order_by("-registration_date")[:5])
    recent_bookings = (
        Booking.objects.filter(machinery__owner=owner)
        .select_related("machinery", "customer__user__profile")
        .order_by("-created_at")[:5]
    )
    return render(
        request,
        "dashboard/owner_dashboard.html",
        {"stats": stats, "machines": machines, "recent_bookings": recent_bookings},
    )


# ---------------------------------------------------------------- RAB
@rab_required
def rab_dashboard(request):
    stats = rab_statistics()
    recent_bookings = (
        Booking.objects.select_related("machinery", "customer__user__profile")
        .order_by("-created_at")[:8]
    )
    recent_maintenance = (
        MaintenanceRecord.objects.select_related("machinery")
        .exclude(status="resolved")
        .order_by("-reported_at")[:5]
    )
    return render(
        request,
        "dashboard/rab_dashboard.html",
        {
            "stats": stats,
            "recent_bookings": recent_bookings,
            "recent_maintenance": recent_maintenance,
            "max_district": max((r["count"] for r in stats["by_district"]), default=1),
        },
    )


def _filters_from_get(request):
    keys = [
        "q", "machinery_type", "category", "province", "district", "sector", "cell",
        "owner", "status", "max_daily_price", "min_daily_price",
    ]
    return {k: request.GET.get(k, "").strip() for k in keys}


@rab_required
def rab_machinery(request):
    """Nationwide machinery list with all search filters."""
    qs = Machinery.objects.select_related("category", "owner__user__profile")
    filters = _filters_from_get(request)
    qs = machinery_queryset_for_search(qs, **filters).order_by("-registration_date")
    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get("page"))
    context = {
        "page_obj": page,
        "filters": filters,
        "types": Machinery.Type.choices,
        "categories": MachineryCategory.objects.filter(is_active=True),
        "statuses": Machinery.Status.choices,
        "query_string": request.GET.urlencode(),
    }
    return render(request, "dashboard/rab_machinery.html", context)


@rab_required
def rab_status(request):
    """Monitor machinery by operational status."""
    status = request.GET.get("status", "")
    qs = Machinery.objects.select_related("category", "owner__user__profile")
    if status:
        qs = qs.filter(operational_status=status)
    qs = qs.order_by("operational_status", "district", "name")
    paginator = Paginator(qs, 20)
    page = paginator.get_page(request.GET.get("page"))
    status_counts = {
        row["operational_status"]: row["c"]
        for row in Machinery.objects.values("operational_status").annotate(c=Count("id"))
    }
    return render(
        request,
        "dashboard/rab_status.html",
        {
            "page_obj": page,
            "current_status": status,
            "statuses": Machinery.Status.choices,
            "status_rows": [(v, label, status_counts.get(v, 0)) for v, label in Machinery.Status.choices],
        },
    )


@rab_required
def rab_owners(request):
    """Registered machinery owners with counts and contact details."""
    q = request.GET.get("q", "").strip()
    owners = MachineryOwner.objects.select_related("user__profile").annotate(
        machinery_count=Count("machinery")
    ).order_by("-created_at")
    if q:
        owners = owners.filter(
            Q(organization_name__icontains=q)
            | Q(user__username__icontains=q)
            | Q(user__email__icontains=q)
            | Q(user__profile__full_name__icontains=q)
            | Q(user__profile__district__icontains=q)
        )
    paginator = Paginator(owners, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "dashboard/rab_owners.html", {"page_obj": page, "q": q})


@rab_required
def rab_map(request):
    """Nationwide machinery map for authorized RAB users (includes exact positions)."""
    machines = Machinery.objects.select_related("category", "owner__user__profile").filter(
        latitude__isnull=False, longitude__isnull=False
    )
    points = [
        {
            "id": m.pk,
            "name": m.name,
            "machinery_id": m.machinery_id,
            "type": m.machinery_type,
            "type_label": m.get_machinery_type_display(),
            "status": m.operational_status,
            "status_label": m.get_operational_status_display(),
            "available": m.is_bookable,
            "lat": float(m.latitude),
            "lng": float(m.longitude),
            "district": m.district,
            "province": m.province,
            "owner": m.owner.display_name,
            "stale": m.location_is_stale(),
            "url": m.get_absolute_url(),
        }
        for m in machines
    ]
    return render(
        request,
        "dashboard/rab_map.html",
        {
            "points": points,
            "types": Machinery.Type.choices,
            "statuses": Machinery.Status.choices,
            "districts": sorted({m.district for m in machines if m.district}),
        },
    )


@rab_required
def rab_maintenance(request):
    status = request.GET.get("status", "")
    records = MaintenanceRecord.objects.select_related(
        "machinery", "reported_by__profile"
    ).order_by("-reported_at")
    if status:
        records = records.filter(status=status)
    paginator = Paginator(records, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "dashboard/rab_maintenance.html",
        {"page_obj": page, "current_status": status, "statuses": MaintenanceRecord.Status.choices},
    )


@rab_required
def rab_bookings(request):
    status = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()
    bookings = Booking.objects.select_related(
        "machinery", "machinery__owner__user__profile", "customer__user__profile"
    ).order_by("-created_at")
    if status:
        bookings = bookings.filter(status=status)
    if q:
        bookings = bookings.filter(
            Q(booking_id__icontains=q)
            | Q(machinery__name__icontains=q)
            | Q(machinery__machinery_id__icontains=q)
            | Q(machinery__district__icontains=q)
        )
    paginator = Paginator(bookings, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "dashboard/rab_bookings.html",
        {
            "page_obj": page,
            "current_status": status,
            "q": q,
            "statuses": Booking.Status.choices,
        },
    )


def _parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _report_date_filter(qs, field, start, end):
    if start:
        qs = qs.filter(**{f"{field}__gte": timezone.make_aware(datetime.combine(start, time.min))})
    if end:
        qs = qs.filter(**{f"{field}__lte": timezone.make_aware(datetime.combine(end, time.max))})
    return qs


@rab_required
def rab_reports(request):
    """Report page with a date range and summary tables."""
    start = _parse_date(request.GET.get("start"))
    end = _parse_date(request.GET.get("end"))
    machines = _report_date_filter(Machinery.objects.all(), "registration_date", start, end)
    bookings = _report_date_filter(Booking.objects.all(), "created_at", start, end)
    maintenance = _report_date_filter(MaintenanceRecord.objects.all(), "reported_at", start, end)

    context = {
        "start": start.isoformat() if start else "",
        "end": end.isoformat() if end else "",
        "machinery_total": machines.count(),
        "bookings_total": bookings.count(),
        "maintenance_total": maintenance.count(),
        "bookings_by_status": bookings.values("status").annotate(count=Count("id")),
        "machinery_by_district": machines.values("district").annotate(count=Count("id")).order_by("-count"),
        "machinery_by_type": [
            {
                "label": dict(Machinery.Type.choices).get(r["machinery_type"], r["machinery_type"]),
                "count": r["count"],
            }
            for r in machines.values("machinery_type").annotate(count=Count("id")).order_by("-count")
        ],
        "bookings_value": sum((b.total_amount for b in bookings), 0),
        "query_string": request.GET.urlencode(),
        "export_types": [
            ("machinery", "Machinery report"),
            ("owners", "Machinery owners report"),
            ("bookings", "Bookings report"),
            ("maintenance", "Maintenance report"),
        ],
    }
    return render(request, "dashboard/rab_reports.html", context)


@rab_required
@require_GET
def rab_reports_csv(request):
    """Export RAB reports as CSV. Supports ?type= and date range ?start=&end=."""
    report_type = request.GET.get("type", "machinery")
    start = _parse_date(request.GET.get("start"))
    end = _parse_date(request.GET.get("end"))
    filename = f"rab_{report_type}_report_{timezone.now().strftime('%Y%m%d_%H%M')}.csv"

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)

    if report_type == "machinery":
        writer.writerow([
            "Machinery ID", "Name", "Category", "Type", "Registration number", "Owner",
            "Province", "District", "Sector", "Cell", "Operational status",
            "Offered for rental", "Daily price (RWF)", "Weekly price (RWF)",
            "Latitude", "Longitude", "GPS device", "Registration date",
        ])
        qs = _report_date_filter(
            Machinery.objects.select_related("category", "owner__user__profile"),
            "registration_date", start, end,
        )
        for m in qs:
            writer.writerow([
                m.machinery_id, m.name, m.category.name, m.get_machinery_type_display(),
                m.registration_number, m.owner.display_name, m.province, m.district,
                m.sector, m.cell, m.get_operational_status_display(), "yes" if m.is_available else "no",
                m.daily_price, m.weekly_price, m.latitude or "", m.longitude or "",
                m.gps_device_id, timezone.localtime(m.registration_date).isoformat(),
            ])
    elif report_type == "owners":
        writer.writerow([
            "Full name", "Organization", "Username", "Email", "Phone",
            "Province", "District", "Sector", "Cell", "Machinery count", "Registered",
        ])
        owners = MachineryOwner.objects.select_related("user__profile").annotate(
            machinery_count=Count("machinery")
        )
        if start:
            owners = owners.filter(created_at__date__gte=start)
        if end:
            owners = owners.filter(created_at__date__lte=end)
        for o in owners:
            p = o.user.profile
            writer.writerow([
                p.full_name, o.organization_name, o.user.username, o.user.email, p.phone,
                p.province, p.district, p.sector, p.cell, o.machinery_count,
                timezone.localtime(o.created_at).isoformat(),
            ])
    elif report_type == "bookings":
        writer.writerow([
            "Booking ID", "Machinery ID", "Machinery", "District", "Customer",
            "Rental type", "Start", "End", "Daily price (RWF)", "Weekly price (RWF)",
            "Total (RWF)", "Status", "Created",
        ])
        qs = _report_date_filter(
            Booking.objects.select_related("machinery", "customer__user__profile"), "created_at", start, end
        )
        for b in qs:
            writer.writerow([
                b.booking_id, b.machinery.machinery_id, b.machinery.name, b.machinery.district,
                b.customer.user.profile.full_name, b.get_rental_type_display(),
                timezone.localtime(b.start_date).isoformat(), timezone.localtime(b.end_date).isoformat(),
                b.daily_price, b.weekly_price, b.total_amount, b.get_status_display(),
                timezone.localtime(b.created_at).isoformat(),
            ])
    elif report_type == "maintenance":
        writer.writerow([
            "Machinery ID", "Machinery", "District", "Title", "Status",
            "Reported by", "Reported at", "Resolved at", "Resolution notes",
        ])
        qs = _report_date_filter(
            MaintenanceRecord.objects.select_related("machinery", "reported_by__profile"),
            "reported_at", start, end,
        )
        for r in qs:
            writer.writerow([
                r.machinery.machinery_id, r.machinery.name, r.machinery.district, r.title,
                r.get_status_display(), r.reported_by.full_display_name,
                timezone.localtime(r.reported_at).isoformat(),
                timezone.localtime(r.resolved_at).isoformat() if r.resolved_at else "",
                r.resolution_notes,
            ])
    else:
        response.status_code = 400
        response.content = "Unknown report type. Use machinery, owners, bookings or maintenance."
    return response


# ---------------------------------------------------------------- system admin
from accounts.models import User as _User


@login_required
def system_admin(request):
    if not (request.user.is_superuser or request.user.is_rab_admin()):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied("Only system administrators can access this page.")
    if request.method == "POST":
        uid = request.POST.get("user_id")
        new_role = request.POST.get("role")
        if uid and new_role in dict(_User.Role.choices):
            u = _User.objects.filter(pk=uid).first()
            if u and not u.is_superuser:
                u.role = new_role
                u.save(update_fields=["role"])
                from django.contrib import messages
                messages.success(request, "Role updated.")
    users = _User.objects.all().order_by("username")
    return render(request, "dashboard/system_admin.html", {"users": users, "roles": _User.Role.choices})


@rab_required
def rab_cultivated_land(request):
    from bookings.models import WorkSession
    from django.db.models import Sum
    district = request.GET.get("district", "").strip()
    year = request.GET.get("year", "").strip()
    qs = WorkSession.objects.filter(estimated_area_ha__isnull=False)
    if district:
        qs = qs.filter(machinery__district__icontains=district)
    if year:
        qs = qs.filter(start_time__year=year)
    total = qs.aggregate(t=Sum("estimated_area_ha"))["t"] or 0
    by_machine = list(qs.values("machinery__machinery_id", "machinery__name", "machinery__district", "booking__land_area_ha").annotate(area=Sum("estimated_area_ha")).order_by("-area")[:50])
    return render(request, "dashboard/rab_cultivated_land.html", {"total": total, "by_machine": by_machine, "district": district})


@rab_required
def rab_stations(request):
    from accounts.models import RABStation
    stations = RABStation.objects.all()
    return render(request, "dashboard/rab_stations.html", {"stations": stations})


@rab_required
def rab_planning(request):
    from accounts.models import DistrictStat, RABStation
    province = request.GET.get("province", "").strip()
    qs = DistrictStat.objects.all()
    if province:
        qs = qs.filter(province=province)
    qs = qs.order_by("-total_population")
    stations = RABStation.objects.all()
    return render(request, "dashboard/rab_planning.html", {"stats": qs, "stations": stations, "province": province, "provinces": ["Kigali City", "Southern", "Western", "Northern", "Eastern"]})
