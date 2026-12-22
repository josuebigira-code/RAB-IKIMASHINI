from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import customer_required, owner_required
from machinery.models import Machinery

from .forms import BookingForm
from .models import Booking
from .services import (
    BookingError,
    accept_booking,
    cancel_booking,
    complete_booking,
    create_booking,
    reject_booking,
    start_booking,
)


# ---------------------------------------------------------------- customer
@customer_required
def create(request, pk):
    """Customer sends a booking request for one machine."""
    machinery = get_object_or_404(
        Machinery.objects.select_related("owner__user__profile", "category"), pk=pk
    )
    if not machinery.is_bookable or machinery.has_open_maintenance():
        messages.error(request, "This machinery is not available for booking.")
        return redirect("machinery:detail", pk=machinery.pk)

    if request.method == "POST":
        form = BookingForm(request.POST, machinery=machinery)
        if form.is_valid():
            try:
                booking = create_booking(
                    machinery.pk,
                    request.user.customer_profile,
                    form.cleaned_data["rental_type"],
                    form.cleaned_data["start_date"],
                    form.cleaned_data["end_date"],
                    form.cleaned_data.get("note", ""),
                )
            except BookingError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(
                    request,
                    f"Booking request {booking.booking_id} was sent to the owner. "
                    "You will see the answer in My Bookings.",
                )
                return redirect("bookings:my_bookings")
    else:
        form = BookingForm(machinery=machinery)
    return render(
        request,
        "bookings/booking_form.html",
        {"form": form, "machinery": machinery},
    )


@customer_required
def my_bookings(request):
    """Customer booking list, filterable by status."""
    qs = Booking.objects.filter(customer=request.user.customer_profile).select_related(
        "machinery", "machinery__owner__user__profile"
    )
    status = request.GET.get("status", "")
    if status:
        qs = qs.filter(status=status)
    paginator = Paginator(qs, 10)
    page = paginator.get_page(request.GET.get("page"))
    context = {
        "page_obj": page,
        "current_status": status,
        "status_choices": Booking.Status.choices,
    }
    return render(request, "bookings/my_bookings.html", context)


@customer_required
def customer_cancel(request, pk):
    """Customer cancels their own pending or confirmed booking."""
    if request.method != "POST":
        return redirect("bookings:my_bookings")
    booking = get_object_or_404(Booking, pk=pk)
    if booking.customer.user_id != request.user.id:
        raise PermissionDenied("You can only cancel your own bookings.")
    try:
        cancel_booking(booking, request.user)
    except BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Booking {booking.booking_id} was cancelled.")
    return redirect("bookings:my_bookings")


# ---------------------------------------------------------------- owner
def _owner_booking_or_403(request, pk):
    booking = get_object_or_404(
        Booking.objects.select_related("machinery", "machinery__owner", "customer__user__profile"),
        pk=pk,
    )
    if booking.machinery.owner.user_id != request.user.id:
        raise PermissionDenied("You can only manage bookings for your own machinery.")
    return booking


@owner_required
def owner_bookings(request):
    """All booking requests for the owner's machinery."""
    qs = Booking.objects.filter(machinery__owner=request.user.owner_profile).select_related(
        "machinery", "customer__user__profile"
    )
    status = request.GET.get("status", "")
    if status:
        qs = qs.filter(status=status)
    paginator = Paginator(qs, 15)
    page = paginator.get_page(request.GET.get("page"))
    context = {
        "page_obj": page,
        "current_status": status,
        "status_choices": Booking.Status.choices,
    }
    return render(request, "bookings/owner_bookings.html", context)


@owner_required
def owner_accept(request, pk):
    if request.method != "POST":
        return redirect("bookings:owner_list")
    booking = _owner_booking_or_403(request, pk)
    try:
        accept_booking(booking, request.user)
    except BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Booking {booking.booking_id} is now confirmed.")
    return redirect("bookings:owner_list")


@owner_required
def owner_reject(request, pk):
    if request.method != "POST":
        return redirect("bookings:owner_list")
    booking = _owner_booking_or_403(request, pk)
    try:
        reject_booking(booking, request.user, request.POST.get("reason", ""))
    except BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Booking {booking.booking_id} was rejected.")
    return redirect("bookings:owner_list")


@owner_required
def owner_start(request, pk):
    if request.method != "POST":
        return redirect("bookings:owner_list")
    booking = _owner_booking_or_403(request, pk)
    try:
        start_booking(booking, request.user)
    except BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Booking {booking.booking_id} is now ongoing.")
    return redirect("bookings:owner_list")


@owner_required
def owner_complete(request, pk):
    if request.method != "POST":
        return redirect("bookings:owner_list")
    booking = _owner_booking_or_403(request, pk)
    try:
        complete_booking(booking, request.user)
    except BookingError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Booking {booking.booking_id} is completed.")
    return redirect("bookings:owner_list")


# ---------------------------------------------------------------- shared detail
@login_required
def booking_detail(request, pk):
    """Booking detail: the customer, the machine owner, or RAB."""
    booking = get_object_or_404(
        Booking.objects.select_related(
            "machinery", "machinery__owner__user", "customer__user__profile"
        ),
        pk=pk,
    )
    user = request.user
    allowed = (
        user.is_rab_admin()
        or booking.customer.user_id == user.id
        or booking.machinery.owner.user_id == user.id
    )
    if not allowed:
        raise PermissionDenied("You cannot view this booking.")
    return render(
        request,
        "bookings/booking_detail.html",
        {"booking": booking, "logs": booking.status_logs.select_related("changed_by")},
    )
