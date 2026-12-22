"""Server-side role checks for web views."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Allow the view only to logged-in users with one of the given roles.

    RAB administrators and superusers pass every role check.
    """

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if user.is_rab_admin() or user.role in roles:
                return view_func(request, *args, **kwargs)
            raise PermissionDenied("You do not have permission to open this page.")

        return wrapper

    return decorator


owner_required = role_required("owner")
customer_required = role_required("customer")
rab_required = role_required("rab_admin")
