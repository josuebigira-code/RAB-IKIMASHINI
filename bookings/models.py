import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import Customer
from machinery.models import Machinery


class Booking(models.Model):
    class RentalType(models.TextChoices):
        HOURLY = "hourly", "Hourly"
        DAILY = "daily", "Daily"
        WEEKLY = "weekly", "Weekly"
        PER_HECTARE = "per_hectare", "Per Hectare"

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
    rental_type = models.CharField(max_length=16, choices=RentalType.choices)
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    # Price agreed when the booking was created. Later price changes do not alter it.
    daily_price = models.DecimalField(max_digits=12, decimal_places=2)
    weekly_price = models.DecimalField(max_digits=12, decimal_places=2)
    hourly_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    price_per_hectare = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    note = models.TextField(blank=True, help_text="Optional message from the customer.")
    land_location = models.CharField(max_length=255, blank=True, help_text="Where the land to be worked is located.")
    land_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    land_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    land_area_ha = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True, help_text="Plot size in hectares given in the booking.")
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


class Payment(models.Model):
    """Simulated payment record for a booking. No real mobile money is used."""

    METHOD_CHOICES = [
        ("mobile_money", "Mobile money (simulated)"),
        ("cash", "Cash"),
        ("bank", "Bank transfer"),
        ("other", "Other"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed"),
        ("failed", "Failed"),
        ("refunded", "Refunded"),
    ]

    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="payment")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default="mobile_money")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    reference = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Payment for {self.booking.booking_id}: {self.amount} ({self.get_status_display()})"


class Rating(models.Model):
    """Customer rating for a completed booking."""

    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="rating")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="ratings")
    score = models.PositiveSmallIntegerField(validators=[])  # 1..5 enforced in form
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Rating {self.score}/5 for {self.booking.booking_id}"


class WorkSession(models.Model):
    """A work session used to estimate cultivated land area."""

    machinery = models.ForeignKey(Machinery, on_delete=models.CASCADE, related_name="work_sessions")
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, null=True, blank=True, related_name="work_sessions")
    start_time = models.DateTimeField()
    end_time = models.DateTimeField(null=True, blank=True)
    distance_m = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    estimated_area_ha = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_time"]

    def __str__(self):
        return f"WorkSession {self.pk} for {self.machinery.machinery_id}"

    def stop(self, end_time=None, distance_m=None):
        from django.utils import timezone

        self.end_time = end_time or timezone.now()
        if distance_m is not None:
            self.distance_m = distance_m
        self.is_active = False
        if self.distance_m is not None and self.machinery.implement_width:
            self.estimated_area_ha = (self.machinery.implement_width * self.distance_m) / 10000
        self.save()
