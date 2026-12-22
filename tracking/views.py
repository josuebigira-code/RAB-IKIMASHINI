from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import owner_required
from machinery.models import Machinery

from .forms import ManualLocationForm
from .models import GPSDevice, MachineryLocation
from .services import record_location


@owner_required
def owner_locations(request):
    """Owner page: last known position of each machine, manual updates, device setup."""
    owner = request.user.owner_profile
    machines = list(
        owner.machinery.select_related("category").order_by("name")
    )
    rows = []
    points = []
    for machine in machines:
        last = machine.last_location()
        rows.append(
            {
                "machinery": machine,
                "last_location": last,
                "is_stale": machine.location_is_stale(),
                "gps_device": getattr(machine, "gps_device", None),
            }
        )
        if machine.has_location():
            points.append(
                {
                    "id": machine.pk,
                    "name": machine.name,
                    "machinery_id": machine.machinery_id,
                    "lat": float(machine.latitude),
                    "lng": float(machine.longitude),
                    "stale": machine.location_is_stale(),
                    "source": last.get_source_display() if last else "",
                    "timestamp": last.timestamp.isoformat() if last else "",
                }
            )
    form = ManualLocationForm(owner=owner)
    return render(
        request,
        "tracking/owner_locations.html",
        {"rows": rows, "form": form, "points": points},
    )


@owner_required
def manual_location_update(request):
    """POST: owner manually reports the position of one of their machines."""
    if request.method != "POST":
        return redirect("tracking:owner_locations")
    form = ManualLocationForm(request.POST, owner=request.user.owner_profile)
    if form.is_valid():
        machinery = form.cleaned_data["machinery"]
        if machinery.owner_id != request.user.owner_profile.id:
            raise PermissionDenied("You can only update your own machinery.")
        record_location(
            machinery,
            form.cleaned_data["latitude"],
            form.cleaned_data["longitude"],
            source=MachineryLocation.Source.MANUAL,
            recorded_by=request.user,
        )
        messages.success(request, f"Location updated for {machinery.name}.")
    else:
        errors = "; ".join(
            f"{field}: {' '.join(msgs)}" for field, msgs in form.errors.items()
        )
        messages.error(request, f"Location was not saved. {errors}")
    return redirect("tracking:owner_locations")


@owner_required
def issue_gps_device(request, pk):
    """POST: create a GPS device credential for one of the owner's machines."""
    if request.method != "POST":
        return redirect("tracking:owner_locations")
    machinery = get_object_or_404(Machinery, pk=pk)
    if machinery.owner_id != request.user.owner_profile.id:
        raise PermissionDenied("You can only add a device to your own machinery.")
    if hasattr(machinery, "gps_device"):
        messages.info(request, "This machine already has a GPS device.")
        return redirect("tracking:owner_locations")
    device, raw_key = GPSDevice.issue(machinery, name=f"Tracker for {machinery.name}")
    # The key is shown once. Store it safely before leaving this page.
    messages.success(
        request,
        f"GPS device {device.device_id} created. API key (shown once): {raw_key} "
        "Keep this key secret. It is not stored in readable form.",
    )
    return redirect("tracking:owner_locations")


@login_required
def location_history(request, pk):
    """Location history of one machine: owner of the machine or RAB only."""
    machinery = get_object_or_404(Machinery, pk=pk)
    user = request.user
    allowed = user.is_rab_admin() or (user.is_owner() and machinery.owner.user_id == user.id)
    if not allowed:
        raise PermissionDenied("You cannot view the location history of this machine.")
    locations = machinery.locations.select_related("gps_device", "recorded_by")[:100]
    return render(
        request,
        "tracking/location_history.html",
        {"machinery": machinery, "locations": locations},
    )
