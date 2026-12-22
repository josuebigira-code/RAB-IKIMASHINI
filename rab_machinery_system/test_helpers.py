"""Shared helpers for the automated tests. Test-only code."""
import itertools
from decimal import Decimal

from accounts.models import User
from machinery.models import Machinery, MachineryCategory
from tracking.models import GPSDevice

_seq = itertools.count(1000)
TEST_PASSWORD = "TestPass!2026x"


def make_user(username, role, district="Gasabo", province="Kigali City", full_name=None):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@example.test",
        password=TEST_PASSWORD,
        role=role,
        phone="+250700000101",
    )
    profile = user.profile
    profile.full_name = full_name or f"Test {username}"
    profile.phone = "+250700000101"
    profile.province = province
    profile.district = district
    profile.sector = "Test Sector"
    profile.cell = "Test Cell"
    profile.address = "Test address"
    profile.save()
    return user


def make_rab(username="rabadmin"):
    user = make_user(username, User.Role.RAB_ADMIN)
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    return user


def make_owner(username="owner"):
    return make_user(username, User.Role.OWNER)


def make_customer(username="customer"):
    return make_user(username, User.Role.CUSTOMER)


def make_category(name="Tractors"):
    category, _ = MachineryCategory.objects.get_or_create(name=name)
    return category


def make_machinery(owner, **overrides):
    """owner may be a User (owner role) or a MachineryOwner."""
    n = next(_seq)
    owner_profile = getattr(owner, "owner_profile", owner)
    values = dict(
        name=f"Machine {n}",
        category=make_category(),
        machinery_type=Machinery.Type.TRACTOR,
        registration_number=f"REG-{n}",
        owner=owner_profile,
        province="Eastern",
        district="Kayonza",
        sector="Test Sector",
        cell="Test Cell",
        latitude=Decimal("-1.883300"),
        longitude=Decimal("30.616700"),
        daily_price=Decimal("40000.00"),
        weekly_price=Decimal("220000.00"),
        is_available=True,
        operational_status=Machinery.Status.AVAILABLE,
    )
    values.update(overrides)
    return Machinery.objects.create(**values)


def issue_device(machinery, name="Test tracker"):
    """Return (device, raw_key)."""
    return GPSDevice.issue(machinery, name=name)
