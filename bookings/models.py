import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import Customer
from machinery.models import Machinery


class Booking(models.Model):
    class RentalType(models.TextChoices):
        DAILY = "daily", "Daily"
        WEEKLY = "weekly", "Weekly"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"
        ONGOING = "ongoing", "Ongoing"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    # Bookings in these states occupy the machinery for their time window.
    BLOCKING_STATUSES = {Status.CONFIRMED, Status.ONGOING}

    booking_id = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    machinery = models.ForeignKey(Machinery, on_delete=models.PROTECT, related_name="bookings")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="bookings")
    rental_type = models.CharField(max_length=10, choices=RentalType.choices)
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    # Price agreed when the booking was created. Later price changes do not alter it.
    daily_price = models.DecimalField(max_digits=12, decimal_places=2)
    weekly_price = models.DecimalField(max_digits=12, decimal_places=2)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    note = models.TextField(blank=True, help_text="Optional message from the customer.")
    rejection_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status_changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["machinery", "status", "start_date", "end_date"]),
            models.Index(fields=["customer", "status"]),
        ]

    def __str__(self):
        return f"{self.booking_id} - {self.machinery.name} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        if not self.booking_id:
            self.booking_id = f"BK-{uuid.uuid4().hex[:8].upper()}"
        super().save(*args, **kwargs)

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "End date must be after the start date."})

    @property
    def duration_days(self):
        """Rental length in days, rounded up. Always at least 1."""
        if not self.start_date or not self.end_date:
            return 0
        seconds = (self.end_date - self.start_date).total_seconds()
        return max(1, int(-(-(seconds // 60) // (60 * 24))))  # ceil to whole days

    @property
    def is_customer_cancellable(self):
        return self.status in {self.Status.PENDING, self.Status.CONFIRMED}

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("bookings:detail", args=[self.pk])


class BookingStatusLog(models.Model):
    """Audit trail of every booking status change."""

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="status_logs")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    note = models.CharField(max_length=255, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at"]

    def __str__(self):
        return f"{self.booking.booking_id}: {self.from_status or 'new'} -> {self.to_status}"
