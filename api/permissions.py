"""Role-based permissions for the REST API."""
from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsRABAdmin(BasePermission):
    message = "Only RAB administrators can access this resource."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_rab_admin())


class IsOwnerRole(BasePermission):
    message = "Only machinery owners can do this."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_owner())


class IsCustomerRole(BasePermission):
    message = "Only customers can do this."

    def has_permission(self, request, view):
        return bool(
            request.user and request.user.is_authenticated and request.user.is_customer()
        )


class IsOwnerOrRAB(BasePermission):
    """Owner accounts and RAB administrators."""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.is_owner() or user.is_rab_admin()))


class ReadOnlyOrOwnerRole(BasePermission):
    """Anyone may read; only owners (and RAB) may write."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        user = request.user
        return bool(user and user.is_authenticated and (user.is_owner() or user.is_rab_admin()))
