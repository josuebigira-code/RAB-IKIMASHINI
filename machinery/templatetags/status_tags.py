from django import template

register = template.Library()

CLASSES = {
    "available": "success",
    "booked": "primary",
    "working": "info",
    "idle": "secondary",
    "under_maintenance": "warning",
    "malfunctioning": "danger",
    "unavailable": "dark",
    "pending": "warning",
    "confirmed": "primary",
    "ongoing": "info",
    "completed": "success",
    "rejected": "danger",
    "cancelled": "secondary",
    "reported": "danger",
    "under_repair": "warning",
    "resolved": "success",
}


@register.filter
def status_class(value):
    """Bootstrap badge class for a machinery, booking or maintenance status."""
    return CLASSES.get(str(value), "secondary")
