from django.conf import settings
from django.db import models
from django.utils import timezone

from machinery.models import Machinery


class MaintenanceRecord(models.Model):
    """A reported problem or maintenance activity for one machine."""

    class Status(models.TextChoices):
        REPORTED = "reported", "Reported"
        UNDER_REPAIR = "under_repair", "Under repair"
        RESOLVED = "resolved", "Resolved"

    machinery = models.ForeignKey(
        Machinery, on_delete=models.CASCADE, related_name="maintenance_records"
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reported_maintenance"
    )
    title = models.CharField(max_length=150)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REPORTED, db_index=True)
    resolution_notes = models.TextField(blank=True)
    reported_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-reported_at"]
        indexes = [models.Index(fields=["machinery", "status"])]

    @property
    def is_open(self):
        return self.status != self.Status.RESOLVED

    def __str__(self):
        return f"{self.machinery.machinery_id}: {self.title} ({self.get_status_display()})"
