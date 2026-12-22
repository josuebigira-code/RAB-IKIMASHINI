from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.crypto import get_random_string

LAT_VALIDATORS = [MinValueValidator(-90), MaxValueValidator(90)]
LNG_VALIDATORS = [MinValueValidator(-180), MaxValueValidator(180)]


class GPSDevice(models.Model):
    """A physical GPS tracker attached to one machine.

    Each device has a device_id and a secret API key. Only a hash of the
    key is stored. The raw key is shown once, when the device is issued.
    """

    machinery = models.OneToOneField(
        "machinery.Machinery", on_delete=models.CASCADE, related_name="gps_device"
    )
    device_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=100, blank=True)
    key_hash = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def set_key(self, raw_key):
        self.key_hash = make_password(raw_key)

    def check_key(self, raw_key):
        if not self.key_hash or not raw_key:
            return False
        return check_password(raw_key, self.key_hash)

    @classmethod
    def issue(cls, machinery, name=""):
        """Create a device and return (device, raw_key). The raw key is not stored."""
        raw_key = get_random_string(40)
        device = cls(
            machinery=machinery,
            device_id=f"GPS-{get_random_string(10, 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789')}",
            name=name,
        )
        device.set_key(raw_key)
        device.save()
        # Link the device identifier to the machinery record.
        machinery.gps_device_id = device.device_id
        machinery.save(update_fields=["gps_device_id"])
        return device, raw_key

    def __str__(self):
        return f"{self.device_id} ({self.machinery.machinery_id})"


class MachineryLocation(models.Model):
    """One reported position of a machine. Old rows form the location history."""

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual update by owner"
        GPS = "gps", "GPS device"

    machinery = models.ForeignKey(
        "machinery.Machinery", on_delete=models.CASCADE, related_name="locations"
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6, validators=LAT_VALIDATORS)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, validators=LNG_VALIDATORS)
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MANUAL)
    gps_device = models.ForeignKey(
        GPSDevice, on_delete=models.SET_NULL, null=True, blank=True, related_name="locations"
    )
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="reported_locations",
    )
    work_session = models.ForeignKey(
        "bookings.WorkSession", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="locations",
    )

    class Meta:
        ordering = ["-timestamp"]
        indexes = [models.Index(fields=["machinery", "-timestamp"])]

    def clean(self):
        if self.latitude is not None and not (-90 <= float(self.latitude) <= 90):
            raise ValidationError({"latitude": "Latitude must be between -90 and 90."})
        if self.longitude is not None and not (-180 <= float(self.longitude) <= 180):
            raise ValidationError({"longitude": "Longitude must be between -180 and 180."})

    @property
    def is_outdated(self):
        """True when the position is older than 24 hours."""
        return self.timestamp < timezone.now() - timezone.timedelta(hours=24)

    def __str__(self):
        return f"{self.machinery.machinery_id} @ {self.latitude},{self.longitude}"
