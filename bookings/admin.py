from django.contrib import admin

from .models import Booking, BookingStatusLog, Payment, Rating, WorkSession


class BookingStatusLogInline(admin.TabularInline):
    model = BookingStatusLog
    extra = 0
    readonly_fields = ("from_status", "to_status", "changed_by", "note", "changed_at")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        "booking_id", "machinery", "customer", "rental_type",
        "start_date", "end_date", "total_amount", "status",
    )
    list_filter = ("status", "rental_type")
    search_fields = ("booking_id", "machinery__machinery_id", "machinery__name")
    readonly_fields = ("booking_id", "daily_price", "weekly_price", "total_amount", "created_at", "updated_at", "status_changed_at")
    inlines = [BookingStatusLogInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("booking", "amount", "method", "status", "created_at")


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ("booking", "customer", "score", "created_at")


@admin.register(WorkSession)
class WorkSessionAdmin(admin.ModelAdmin):
    list_display = ("machinery", "booking", "start_time", "end_time", "distance_m", "estimated_area_ha", "is_active")


@admin.register(BookingStatusLog)
class BookingStatusLogAdmin(admin.ModelAdmin):
    list_display = ("booking", "from_status", "to_status", "changed_by", "changed_at")
    readonly_fields = ("changed_at",)
