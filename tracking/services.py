"""Location services shared by the web views and the REST API."""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from .models import MachineryLocation


def validate_coordinates(lat, lng):
    """Validate and return (Decimal latitude, Decimal longitude).

    Raises ValueError when a value is missing, not numeric, or out of range.
    """
    if lat in (None, "") or lng in (None, ""):
        raise ValueError("Both latitude and longitude are required.")
    try:
        lat_d = Decimal(str(lat))
        lng_d = Decimal(str(lng))
    except (InvalidOperation, ValueError):
        raise ValueError("Latitude and longitude must be numbers.")
    if not lat_d.is_finite() or not lng_d.is_finite():
        raise ValueError("Latitude and longitude must be finite numbers.")
    if lat_d < -90 or lat_d > 90:
        raise ValueError("Latitude must be between -90 and 90.")
    if lng_d < -180 or lng_d > 180:
        raise ValueError("Longitude must be between -180 and 180.")
    return lat_d, lng_d


@transaction.atomic
def record_location(machinery, lat, lng, *, source, gps_device=None, recorded_by=None, timestamp=None):
    """Store a new location and update the machine's last known position."""
    lat_d, lng_d = validate_coordinates(lat, lng)
    now = timezone.now()
    if timestamp is not None and timestamp > now + timezone.timedelta(minutes=5):
        raise ValueError("Timestamp cannot be in the future.")
    location = MachineryLocation.objects.create(
        machinery=machinery,
        latitude=lat_d,
        longitude=lng_d,
        timestamp=timestamp or now,
        source=source,
        gps_device=gps_device,
        recorded_by=recorded_by if getattr(recorded_by, "is_authenticated", False) else None,
    )
    # Update the machine's "last known location" fields.
    machinery.latitude = lat_d
    machinery.longitude = lng_d
    update_fields = ["latitude", "longitude"]
    if gps_device and machinery.gps_device_id != gps_device.device_id:
        machinery.gps_device_id = gps_device.device_id
        update_fields.append("gps_device_id")
    machinery.save(update_fields=update_fields)
    if gps_device:
        gps_device.last_seen = now
        gps_device.save(update_fields=["last_seen"])
    return location
