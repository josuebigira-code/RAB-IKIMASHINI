"""Maintenance services keep machine status and maintenance state consistent."""
from django.db import transaction
from django.utils import timezone

from machinery.models import Machinery

from .models import MaintenanceRecord


@transaction.atomic
def report_maintenance(machinery, reported_by, title, description):
    """Create a report. The machine becomes Malfunctioning and is not offered."""
    machinery = Machinery.objects.select_for_update().get(pk=machinery.pk)
    record = MaintenanceRecord.objects.create(
        machinery=machinery,
        reported_by=reported_by,
        title=title,
        description=description,
    )
    machinery.operational_status = Machinery.Status.MALFUNCTIONING
    machinery.is_available = False
    machinery.save(update_fields=["operational_status", "is_available", "updated_at"])
    # Simulated SMS notice to RAB administrators.
    from accounts.models import Notification, User
    for rab in User.objects.filter(role=User.Role.RAB_ADMIN):
        Notification.objects.create(
            user=rab,
            title="Machine fault reported",
            message="Machine %s reported a problem: %s" % (machinery.machinery_id, title),
            channel="sms",
        )
    return record


@transaction.atomic
def update_maintenance_status(record, new_status, notes=""):
    """Move a record through Reported -> Under repair -> Resolved."""
    valid = {choice[0] for choice in MaintenanceRecord.Status.choices}
    if new_status not in valid:
        raise ValueError("Invalid maintenance status.")
    if record.status == MaintenanceRecord.Status.RESOLVED and new_status != record.status:
        raise ValueError("A resolved record cannot be reopened.")
    machinery = Machinery.objects.select_for_update().get(pk=record.machinery_id)
    record.status = new_status
    if notes:
        record.resolution_notes = notes
    if new_status == MaintenanceRecord.Status.UNDER_REPAIR:
        machinery.operational_status = Machinery.Status.UNDER_MAINTENANCE
        machinery.is_available = False
    elif new_status == MaintenanceRecord.Status.RESOLVED:
        record.resolved_at = timezone.now()
        # Only return the machine to service when no other repair is open.
        other_open = machinery.maintenance_records.exclude(pk=record.pk).exclude(
            status=MaintenanceRecord.Status.RESOLVED
        ).exists()
        if not other_open and machinery.operational_status in {
            Machinery.Status.MALFUNCTIONING,
            Machinery.Status.UNDER_MAINTENANCE,
        }:
            machinery.operational_status = Machinery.Status.AVAILABLE
            machinery.is_available = True
    record.save()
    machinery.save(update_fields=["operational_status", "is_available", "updated_at"])
    return record
