from django.contrib import admin

from .models import Machinery, MachineryAttachment, MachineryCategory, RentalPrice


@admin.register(MachineryCategory)
class MachineryCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    list_editable = ("is_active",)


@admin.register(Machinery)
class MachineryAdmin(admin.ModelAdmin):
    list_display = (
        "machinery_id", "name", "machinery_type", "owner", "district",
        "operational_status", "is_available", "daily_price", "weekly_price",
    )
    list_filter = ("operational_status", "machinery_type", "province", "district", "is_available")
    search_fields = ("machinery_id", "name", "registration_number", "manufacturer")
    readonly_fields = ("machinery_id", "registration_date", "updated_at")


@admin.register(MachineryAttachment)
class MachineryAttachmentAdmin(admin.ModelAdmin):
    list_display = ("machinery", "title", "uploaded_at")


@admin.register(RentalPrice)
class RentalPriceAdmin(admin.ModelAdmin):
    list_display = ("machinery", "daily_price", "weekly_price", "effective_from", "set_by")
    readonly_fields = ("effective_from",)
