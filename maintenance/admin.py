from django.contrib import admin

from .models import MaintenanceRecord


@admin.register(MaintenanceRecord)
class MaintenanceRecordAdmin(admin.ModelAdmin):
    list_display = ("machinery", "title", "status", "reported_by", "reported_at", "resolved_at")
    list_filter = ("status",)
    search_fields = ("machinery__machinery_id", "machinery__name", "title")
    readonly_fields = ("reported_at", "updated_at", "resolved_at")
