from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseNotFound
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import owner_required
from accounts.models import MachineryOwner
from accounts.rwanda import DISTRICT_CHOICES, DISTRICT_PROVINCE, PROVINCE_CHOICES, district_center

from .forms import MachineryForm
from .models import Machinery, MachineryCategory, RentalPrice
from .services import bookable_machinery, machinery_queryset_for_search


def _filter_context(request):
    return {
        "types": Machinery.Type.choices,
        "categories": MachineryCategory.objects.filter(is_active=True),
        "provinces": PROVINCE_CHOICES,
        "districts": DISTRICT_CHOICES,
    }


def machinery_list(request):
    """Public list of machinery offered for rental."""
    qs = bookable_machinery().select_related("category", "owner__user__profile")
    filters = {
        "q": request.GET.get("q", "").strip(),
        "machinery_type": request.GET.get("machinery_type", ""),
        "category": request.GET.get("category", ""),
        "province": request.GET.get("province", ""),
        "district": request.GET.get("district", ""),
        "max_daily_price": request.GET.get("max_daily_price", ""),
        "min_daily_price": request.GET.get("min_daily_price", ""),
    }
    qs = machinery_queryset_for_search(qs, **filters).order_by("-registration_date")
    paginator = Paginator(qs, 9)
    page = paginator.get_page(request.GET.get("page"))
    context = {"page_obj": page, "filters": filters, **_filter_context(request)}
    return render(request, "machinery/machinery_list.html", context)


def machinery_detail(request, pk):
    """Machinery details. Non-bookable machines are visible to owner and RAB only."""
    machinery = get_object_or_404(
        Machinery.objects.select_related("owner__user__profile", "category"), pk=pk
    )
    user = request.user
    is_owner_of = user.is_authenticated and machinery.owner.user_id == user.id
    is_rab = user.is_authenticated and user.is_rab_admin()
    if not machinery.is_bookable and not (is_owner_of or is_rab):
        return HttpResponseNotFound("This machinery is not available for viewing.")

    privileged = is_owner_of or is_rab
    if machinery.has_location():
        if privileged:
            map_lat = machinery.latitude
            map_lng = machinery.longitude
        else:
            # Approximate only: round to two decimals so the exact position is not exposed.
            map_lat = round(float(machinery.latitude), 2)
            map_lng = round(float(machinery.longitude), 2)
    else:
        map_lat = None
        map_lng = None
    context = {
        "machinery": machinery,
        "is_owner_of": is_owner_of,
        "is_rab": is_rab,
        "show_exact_location": privileged,
        "map_latitude": map_lat,
        "map_longitude": map_lng,
        "last_location": machinery.last_location(),
        "location_is_stale": machinery.location_is_stale(),
        "can_book": (
            user.is_authenticated
            and user.is_customer()
            and machinery.is_bookable
        ),
        "price_history": machinery.price_history.all()[:10],
    }
    return render(request, "machinery/machinery_detail.html", context)


@owner_required
def owner_machinery_list(request):
    owner = request.user.owner_profile
    qs = owner.machinery.select_related("category").order_by("-registration_date")
    status = request.GET.get("status", "")
    if status:
        qs = qs.filter(operational_status=status)
    context = {
        "machinery_list": qs,
        "status_choices": Machinery.Status.choices,
        "current_status": status,
    }
    return render(request, "machinery/owner_machinery_list.html", context)


@owner_required
def machinery_create(request):
    owner = request.user.owner_profile
    if request.method == "POST":
        form = MachineryForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                machinery = form.save(commit=False)
                machinery.owner = owner
                machinery.verification_status = "pending"
                machinery.save()
                RentalPrice.objects.create(
                    machinery=machinery,
                    daily_price=machinery.daily_price,
                    weekly_price=machinery.weekly_price,
                    hourly_price=machinery.hourly_price,
                    price_per_hectare=machinery.price_per_hectare,
                    set_by=request.user,
                )
            messages.success(request, f"Machinery {machinery.machinery_id} was registered.")
            return redirect("machinery:owner_list")
    else:
        form = MachineryForm(initial={"is_available": True, "operational_status": Machinery.Status.AVAILABLE})
    return render(request, "machinery/machinery_form.html", {"form": form, "is_edit": False, "district_province": DISTRICT_PROVINCE})


@owner_required
def machinery_edit(request, pk):
    machinery = get_object_or_404(Machinery, pk=pk)
    if machinery.owner.user_id != request.user.id:
        raise PermissionDenied("You can only edit your own machinery.")
    old_daily, old_weekly = machinery.daily_price, machinery.weekly_price
    if request.method == "POST":
        form = MachineryForm(request.POST, request.FILES, instance=machinery)
        if form.is_valid():
            with transaction.atomic():
                machinery = form.save()
                if machinery.daily_price != old_daily or machinery.weekly_price != old_weekly:
                    RentalPrice.objects.create(
                        machinery=machinery,
                        daily_price=machinery.daily_price,
                        weekly_price=machinery.weekly_price,
                        hourly_price=machinery.hourly_price,
                        price_per_hectare=machinery.price_per_hectare,
                        set_by=request.user,
                    )
            messages.success(request, "Machinery information was updated.")
            return redirect("machinery:owner_list")
    else:
        form = MachineryForm(instance=machinery)
    return render(
        request,
        "machinery/machinery_form.html",
        {"form": form, "machinery": machinery, "is_edit": True, "district_province": DISTRICT_PROVINCE},
    )


@owner_required
def machinery_toggle_availability(request, pk):
    """Owner switch to offer / stop offering a machine for rental."""
    if request.method != "POST":
        return redirect("machinery:owner_list")
    machinery = get_object_or_404(Machinery, pk=pk)
    if machinery.owner.user_id != request.user.id:
        raise PermissionDenied("You can only manage your own machinery.")
    if machinery.is_available:
        machinery.is_available = False
        messages.success(request, f"{machinery.name} is no longer offered for rental.")
    else:
        if machinery.is_blocked or machinery.has_open_maintenance():
            messages.error(
                request,
                "This machine cannot be offered while it is malfunctioning, in maintenance or unavailable.",
            )
        else:
            machinery.is_available = True
            messages.success(request, f"{machinery.name} is now offered for rental.")
    machinery.save()
    return redirect(request.POST.get("next") or "machinery:owner_list")


@owner_required
def owner_map(request):
    """Map with only the logged-in owner's machinery."""
    machines = request.user.owner_profile.machinery.select_related("category")
    points = [
        {
            "id": m.pk,
            "name": m.name,
            "machinery_id": m.machinery_id,
            "type": m.get_machinery_type_display(),
            "status": m.get_operational_status_display(),
            "status_code": m.operational_status,
            "available": m.is_bookable,
            "lat": float(m.latitude),
            "lng": float(m.longitude),
            "price": str(m.daily_price),
            "url": m.get_absolute_url(),
        }
        for m in machines
        if m.has_location()
    ]
    return render(request, "machinery/owner_map.html", {"points": points})


@login_required
def nearby_machinery_page(request):
    """Customer page: find machinery near the browser GPS position or a chosen district."""
    district_data = {
        name: {"lat": lat, "lng": lng}
        for name in [d[0] for d in DISTRICT_CHOICES]
        for lat, lng in [district_center(name)]
        if lat is not None
    }
    context = {
        "types": Machinery.Type.choices,
        "categories": MachineryCategory.objects.filter(is_active=True),
        "districts": DISTRICT_CHOICES,
        "district_data": district_data,
    }
    return render(request, "machinery/nearby.html", context)


def search_machinery(request):
    """Search page for customers with location and price filters."""
    qs = bookable_machinery().select_related("category", "owner__user__profile")
    filters = {
        "q": request.GET.get("q", "").strip(),
        "machinery_type": request.GET.get("machinery_type", ""),
        "category": request.GET.get("category", ""),
        "province": request.GET.get("province", ""),
        "district": request.GET.get("district", ""),
        "sector": request.GET.get("sector", "").strip(),
        "max_daily_price": request.GET.get("max_daily_price", ""),
        "min_daily_price": request.GET.get("min_daily_price", ""),
    }
    qs = machinery_queryset_for_search(qs, **filters)
    sort = request.GET.get("sort", "")
    if sort == "price_asc":
        qs = qs.order_by("daily_price")
    elif sort == "price_desc":
        qs = qs.order_by("-daily_price")
    else:
        qs = qs.order_by("-registration_date")
    paginator = Paginator(qs, 9)
    page = paginator.get_page(request.GET.get("page"))
    context = {"page_obj": page, "filters": filters, "sort": sort, **_filter_context(request)}
    return render(request, "machinery/search.html", context)
