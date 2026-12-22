from django.contrib import admin

from .models import GPSDevice, MachineryLocation


@admin.register(GPSDevice)
class GPSDeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "machinery", "name", "is_active", "last_seen", "created_at")
    list_filter = ("is_active",)
    search_fields = ("device_id", "machinery__machinery_id")
    readonly_fields = ("key_hash", "last_seen", "created_at")


@admin.register(MachineryLocation)
class MachineryLocationAdmin(admin.ModelAdmin):
    list_display = ("machinery", "latitude", "longitude", "source", "timestamp")
    list_filter = ("source",)
    search_fields = ("machinery__machinery_id", "machinery__name")
    date_hierarchy = "timestamp"
