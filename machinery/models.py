import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from accounts.models import MachineryOwner
from accounts.rwanda import DISTRICT_CHOICES, DISTRICT_PROVINCE, PROVINCE_CHOICES

lat_validator = MinValueValidator(-90)
lat_max_validator = MaxValueValidator(90)
lng_validator = MinValueValidator(-180)
lng_max_validator = MaxValueValidator(180)


class MachineryCategory(models.Model):
    """Manageable list of machinery categories (tractors, tillers, ...)."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "machinery categories"

    def __str__(self):
        return self.name


class Machinery(models.Model):
    class Type(models.TextChoices):
        TRACTOR = "tractor", "Tractor"
        WATER_PUMP = "water_pump", "Water Pumping Machine"
        POWER_TILLER = "power_tiller", "Power Tiller"
        CULTIVATOR = "cultivator", "Cultivator"
        PLOUGH = "plough", "Ploughing Machinery"
        HARVESTER = "harvester", "Harvester"
        SPRAYER = "sprayer", "Sprayer"
        OTHER = "other", "Other Agricultural Machinery"

    class Status(models.TextChoices):
        AVAILABLE = "available", "Available"
        BOOKED = "booked", "Booked"
        WORKING = "working", "Working"
        IDLE = "idle", "Idle"
        UNDER_MAINTENANCE = "under_maintenance", "Under Maintenance"
        MALFUNCTIONING = "malfunctioning", "Malfunctioning"
        UNAVAILABLE = "unavailable", "Unavailable"

    # A machine in one of these states must never be offered for booking.
    BLOCKED_STATUSES = {
        Status.UNDER_MAINTENANCE,
        Status.MALFUNCTIONING,
        Status.UNAVAILABLE,
    }
    # States from which a new booking can be accepted.
    # A working machine may still be booked for future, non-overlapping dates.
    BOOKABLE_STATUSES = {Status.AVAILABLE, Status.IDLE, Status.BOOKED, Status.WORKING}

    machinery_id = models.CharField(
        max_length=30, unique=True, editable=False, blank=True,
        help_text="System generated unique machinery identifier.",
    )
    name = models.CharField(max_length=150)
    category = models.ForeignKey(
        MachineryCategory, on_delete=models.PROTECT, related_name="machinery"
    )
    machinery_type = models.CharField(max_length=30, choices=Type.choices)
    registration_number = models.CharField(max_length=60, unique=True)
    description = models.TextField(blank=True)
    manufacturer = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=100, blank=True)
    year_of_manufacture = models.PositiveSmallIntegerField(null=True, blank=True)
    photo = models.ImageField(upload_to="machinery/%Y/%m/", blank=True)
    owner = models.ForeignKey(
        MachineryOwner, on_delete=models.PROTECT, related_name="machinery"
    )
    province = models.CharField(max_length=50, choices=PROVINCE_CHOICES)
    district = models.CharField(max_length=50, choices=DISTRICT_CHOICES, db_index=True)
    sector = models.CharField(max_length=80, blank=True)
    cell = models.CharField(max_length=80, blank=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[lat_validator, lat_max_validator],
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[lng_validator, lng_max_validator],
    )
    gps_device_id = models.CharField(
        max_length=64, blank=True,
        help_text="Identifier of an installed GPS tracker, if any.",
    )
    implement_width = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
        help_text="Width of the working implement in metres, used to estimate cultivated area.",
    )
    VERIFICATION_CHOICES = [
        ("pending", "Pending verification"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    ]
    verification_status = models.CharField(
        max_length=20, choices=VERIFICATION_CHOICES, default="verified", db_index=True
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="verified_machinery",
    )
    daily_price = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(0)],
        help_text="Daily rental price in RWF.",
    )
    weekly_price = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(0)],
        help_text="Weekly rental price in RWF.",
    )
    hourly_price = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
        help_text="Hourly rental price in RWF (optional).",
    )
    price_per_hectare = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
        help_text="Price per hectare in RWF (optional).",
    )
    is_available = models.BooleanField(
        default=True, help_text="Owner switch: offer this machine for rental."
    )
    operational_status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.AVAILABLE,
        db_index=True,
    )
    registration_date = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-registration_date"]
        indexes = [
            models.Index(fields=["district", "operational_status"]),
            models.Index(fields=["province", "machinery_type"]),
        ]
        verbose_name_plural = "machinery"

    def __str__(self):
        return f"{self.name} ({self.machinery_id})"

    def clean(self):
        errors = {}
        if self.district and self.province:
            expected = DISTRICT_PROVINCE.get(self.district)
            if expected and expected != self.province:
                errors["district"] = (
                    f"District {self.district} is in {expected}, not in {self.province}."
                )
        if (self.latitude is None) != (self.longitude is None):
            errors["latitude"] = "Give both latitude and longitude, or leave both empty."
        if self.daily_price is not None and self.daily_price < 0:
            errors["daily_price"] = "Price cannot be negative."
        if self.weekly_price is not None and self.weekly_price < 0:
            errors["weekly_price"] = "Price cannot be negative."
        if self.year_of_manufacture and self.year_of_manufacture > timezone.now().year + 1:
            errors["year_of_manufacture"] = "Year of manufacture is in the future."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.machinery_id:
            self.machinery_id = f"RAB-{uuid.uuid4().hex[:8].upper()}"
        # Prevent contradictory states: a blocked machine is never offered.
        if self.operational_status in self.BLOCKED_STATUSES:
            self.is_available = False
        # Keep a GPS device link in sync when a device is attached.
        device = getattr(self, "gps_device", None) if self.pk else None
        if device and not self.gps_device_id:
            self.gps_device_id = device.device_id
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("machinery:detail", args=[self.pk])

    # ----- status helpers -----
    @property
    def is_bookable(self):
        """True when a customer may send a new booking request."""
        return (
            self.is_available
            and self.operational_status in self.BOOKABLE_STATUSES
            and self.verification_status == "verified"
        )

    @property
    def is_blocked(self):
        return self.operational_status in self.BLOCKED_STATUSES

    def has_open_maintenance(self):
        return self.maintenance_records.exclude(status="resolved").exists()

    def has_location(self):
        return self.latitude is not None and self.longitude is not None

    def last_location(self):
        return self.locations.order_by("-timestamp").first()

    def location_is_stale(self, max_age_hours=24):
        """GPS data is outdated when the last location is older than max_age_hours."""
        loc = self.last_location()
        if loc is None:
            return True
        return loc.timestamp < timezone.now() - timezone.timedelta(hours=max_age_hours)

    @property
    def has_gps_device(self):
        return hasattr(self, "gps_device")

    def can_owner_set_status(self, new_status):
        """Owners may only switch between free states while no repair is open."""
        allowed = {self.Status.AVAILABLE, self.Status.IDLE, self.Status.UNAVAILABLE}
        if new_status not in allowed:
            return False
        if self.has_open_maintenance() and new_status != self.operational_status:
            return False
        return True


class RentalPrice(models.Model):
    """Price history. Every price change adds a record; bookings keep their own copy."""

    machinery = models.ForeignKey(
        Machinery, on_delete=models.CASCADE, related_name="price_history"
    )
    daily_price = models.DecimalField(max_digits=12, decimal_places=2)
    weekly_price = models.DecimalField(max_digits=12, decimal_places=2)
    hourly_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    price_per_hectare = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    effective_from = models.DateTimeField(auto_now_add=True, db_index=True)
    set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["-effective_from"]

    def __str__(self):
        return f"{self.machinery.machinery_id}: {self.daily_price}/{self.weekly_price} RWF"


class MachineryAttachment(models.Model):
    """Extra documents or photos attached to a machine."""

    machinery = models.ForeignKey(Machinery, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField(max_length=150, blank=True)
    file = models.FileField(upload_to="machinery/attachments/%Y/%m/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.machinery.machinery_id}: {self.title or self.file.name}"
