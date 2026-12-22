from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Customer, MachineryOwner, Message, Notification, User, UserProfile


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "is_staff", "is_active")
    list_filter = ("role", "is_staff", "is_active")
    fieldsets = UserAdmin.fieldsets + (("RAB role", {"fields": ("role", "phone")}),)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "user", "province", "district", "sector", "cell")
    search_fields = ("full_name", "user__username", "district")


@admin.register(MachineryOwner)
class MachineryOwnerAdmin(admin.ModelAdmin):
    list_display = ("__str__", "user", "organization_name", "created_at")
    search_fields = ("organization_name", "user__username")


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("__str__", "user", "created_at")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("subject", "sender", "recipient", "created_at", "read_at")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "channel", "created_at", "is_read")
