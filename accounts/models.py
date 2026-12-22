from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

from .rwanda import DISTRICT_CHOICES, PROVINCE_CHOICES

phone_validator = RegexValidator(
    regex=r"^\+?[0-9 \-]{7,20}$",
    message="Enter a valid phone number. Use digits, spaces or a leading +.",
)


class RwandaLocation(models.Model):
    """A node in Rwanda's administrative hierarchy (province -> district -> sector -> cell -> village)."""
    LEVEL_PROVINCE = "province"
    LEVEL_DISTRICT = "district"
    LEVEL_SECTOR = "sector"
    LEVEL_CELL = "cell"
    LEVEL_VILLAGE = "village"
    LEVEL_CHOICES = (
        (LEVEL_PROVINCE, "Province"),
        (LEVEL_DISTRICT, "District"),
        (LEVEL_SECTOR, "Sector"),
        (LEVEL_CELL, "Cell"),
        (LEVEL_VILLAGE, "Village"),
    )
    level = models.CharField(max_length=12, choices=LEVEL_CHOICES)
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE, related_name="children")

    class Meta:
        ordering = ["level", "name"]
        indexes = [models.Index(fields=["level", "name"])]

    def __str__(self):
        return f"{self.name} ({self.level})"


class RABStation(models.Model):
    """A RAB research and extension station."""
    name = models.CharField(max_length=100)
    province = models.CharField(max_length=50)
    district = models.CharField(max_length=50)
    sector = models.CharField(max_length=50, blank=True)
    cell = models.CharField(max_length=50, blank=True)
    village = models.CharField(max_length=50, blank=True)
    manager_name = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    coverage_districts = models.CharField(max_length=255, blank=True, help_text="Districts covered by this station.")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class DistrictStat(models.Model):
    """Population and planning data for a district (RPHC 2022)."""
    district = models.CharField(max_length=50, unique=True)
    province = models.CharField(max_length=50)
    total_population = models.IntegerField()
    urban_population = models.IntegerField(default=0)
    rural_population = models.IntegerField(default=0)
    population_density = models.IntegerField(default=0)

    class Meta:
        ordering = ["district"]

    def __str__(self):
        return f"{self.district} ({self.total_population})"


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

    VERIFICATION_CHOICES = [
        ("pending", "Pending verification"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="owner_profile")
    organization_name = models.CharField(max_length=150, blank=True)
    national_id = models.CharField(
        max_length=30, blank=True,
        help_text="National ID number of the owner. Kept private to RAB.",
    )
    verification_status = models.CharField(
        max_length=20, choices=VERIFICATION_CHOICES, default="verified", db_index=True
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="verified_owners"
    )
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


class Message(models.Model):
    """A message sent by RAB to an owner (or between users)."""

    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_messages")
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_messages")
    subject = models.CharField(max_length=150)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} ({self.sender} -> {self.recipient})"

    @property
    def is_read(self):
        return self.read_at is not None


class Notification(models.Model):
    """Simulated SMS / in-app notice. No real SMS service is used."""

    CHANNEL_CHOICES = [("sms", "SMS"), ("in_app", "In-app")]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=150)
    message = models.TextField()
    channel = models.CharField(max_length=10, choices=CHANNEL_CHOICES, default="in_app")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.channel})"
