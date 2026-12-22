from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import owner_required
from machinery.models import Machinery

from .forms import MaintenanceReportForm, MaintenanceUpdateForm
from .models import MaintenanceRecord
from .services import report_maintenance, update_maintenance_status


@owner_required
def maintenance_list(request):
    """Owner page: reports for their own machinery."""
    owner = request.user.owner_profile
    records = MaintenanceRecord.objects.filter(machinery__owner=owner).select_related(
        "machinery", "reported_by__profile"
    )
    machines = owner.machinery.all()
    return render(
        request,
        "maintenance/maintenance_list.html",
        {"records": records, "machines": machines, "status_choices": MaintenanceRecord.Status.choices},
    )


@owner_required
def maintenance_create(request):
    owner = request.user.owner_profile
    if not owner.machinery.exists():
        messages.info(request, "Register a machine before reporting a maintenance problem.")
        return redirect("machinery:create")
    if request.method == "POST":
        form = MaintenanceReportForm(request.POST, owner=owner)
        if form.is_valid():
            machinery = form.cleaned_data["machinery"]
            if machinery.owner_id != owner.id:
                raise PermissionDenied("You can only report problems for your own machinery.")
            record = report_maintenance(
                machinery,
                request.user,
                form.cleaned_data["title"],
                form.cleaned_data["description"],
            )
            messages.success(
                request,
                f"Problem reported for {machinery.name}. The machine is now marked Malfunctioning "
                "and removed from rental offers.",
            )
            return redirect("maintenance:list")
    else:
        initial = {}
        machine_id = request.GET.get("machinery")
        if machine_id and owner.machinery.filter(pk=machine_id).exists():
            initial["machinery"] = machine_id
        form = MaintenanceReportForm(owner=owner, initial=initial)
    return render(request, "maintenance/maintenance_form.html", {"form": form})


@owner_required
def maintenance_update(request, pk):
    record = get_object_or_404(
        MaintenanceRecord.objects.select_related("machinery", "machinery__owner"),
        pk=pk,
    )
    if record.machinery.owner.user_id != request.user.id:
        raise PermissionDenied("You can only update maintenance records of your own machinery.")
    if record.status == MaintenanceRecord.Status.RESOLVED:
        messages.info(request, "This maintenance record is already resolved.")
        return redirect("maintenance:list")
    if request.method == "POST":
        form = MaintenanceUpdateForm(request.POST)
        if form.is_valid():
            try:
                update_maintenance_status(
                    record,
                    form.cleaned_data["status"],
                    form.cleaned_data.get("resolution_notes", ""),
                )
            except ValueError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(
                    request,
                    f"Maintenance record for {record.machinery.name} updated to "
                    f"{record.get_status_display()}.",
                )
                return redirect("maintenance:list")
    else:
        initial_status = (
            MaintenanceRecord.Status.UNDER_REPAIR
            if record.status == MaintenanceRecord.Status.REPORTED
            else MaintenanceRecord.Status.RESOLVED
        )
        form = MaintenanceUpdateForm(initial={"status": initial_status})
    return render(
        request,
        "maintenance/maintenance_update.html",
        {"form": form, "record": record},
    )
