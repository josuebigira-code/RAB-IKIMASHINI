from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views.generic import TemplateView

from .forms import ProfileForm, RegistrationForm
from .models import User
from .rwanda import DISTRICT_PROVINCE


class RoleLoginView(LoginView):
    """Login page that sends each role to its own dashboard."""

    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        user = self.request.user
        if user.is_rab_admin():
            return reverse("dashboard:rab")
        if user.is_owner():
            return reverse("dashboard:owner")
        return reverse("dashboard:customer")


class RoleLogoutView(LogoutView):
    next_page = reverse_lazy("dashboard:landing")


def register(request):
    """Public registration for customers and machinery owners."""
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Your account was created. Welcome!")
            if user.is_rab_admin():
                return redirect("dashboard:rab")
            if user.is_owner():
                return redirect("dashboard:owner")
            return redirect("dashboard:customer")
    else:
        form = RegistrationForm()
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    """View and edit the logged-in user's profile."""
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=request.user.profile, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile was updated.")
            return redirect("accounts:profile")
    else:
        form = ProfileForm(instance=request.user.profile, user=request.user)

    context = {
        "form": form,
        "user_obj": request.user,
        "dashboard_url": reverse("dashboard:home"),
        "district_province": DISTRICT_PROVINCE,
    }
    return render(request, "accounts/profile.html", context)
