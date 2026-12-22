from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

from .rwanda import DISTRICT_CHOICES, PROVINCE_CHOICES

phone_validator = RegexValidator(
    regex=r"^\+?[0-9 \-]{7,20}$",
    message="Enter a valid phone number. Use digits, spaces or a leading +.",
)


class User(AbstractUser):
    """Custom user with a role. One account has exactly one role."""

    class Role(models.TextChoices):
        RAB_ADMIN = "rab_admin", "RAB Administrator"
        OWNER = "owner", "Machinery Owner"
        CUSTOMER = "customer", "Customer / Farmer"

    role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.CUSTOMER, db_index=True
    )
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])

    def is_rab_admin(self):
        return self.role == self.Role.RAB_ADMIN or self.is_superuser

    def is_owner(self):
        return self.role == self.Role.OWNER

    def is_customer(self):
        return self.role == self.Role.CUSTOMER

    @property
    def full_display_name(self):
        profile = getattr(self, "profile", None)
        if profile and profile.full_name:
            return profile.full_name
        return self.get_full_name() or self.username

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


class UserProfile(models.Model):
    """Contact and location details for any user."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    province = models.CharField(max_length=50, choices=PROVINCE_CHOICES, blank=True)
    district = models.CharField(max_length=50, choices=DISTRICT_CHOICES, blank=True)
    sector = models.CharField(max_length=80, blank=True)
    cell = models.CharField(max_length=80, blank=True)
    address = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"Profile: {self.full_name or self.user.username}"


class MachineryOwner(models.Model):
    """Extra data for a machinery owner account."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="owner_profile")
    organization_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def profile(self):
        return self.user.profile

    @property
    def display_name(self):
        if self.organization_name:
            return self.organization_name
        return self.user.full_display_name

    def __str__(self):
        return self.display_name


class Customer(models.Model):
    """Extra data for a customer / farmer account."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="customer_profile")
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def profile(self):
        return self.user.profile

    def __str__(self):
        return self.user.full_display_name
