from django.utils import timezone
from rest_framework import serializers

from accounts.models import MachineryOwner
from accounts.rwanda import DISTRICT_PROVINCE
from bookings.models import Booking, Payment, Rating, WorkSession
from bookings.services import BookingError, calculate_rental_cost
from machinery.models import Machinery, MachineryCategory, RentalPrice
from maintenance.models import MaintenanceRecord
from tracking.models import MachineryLocation

OWNER_FREE_STATUSES = {
    Machinery.Status.AVAILABLE,
    Machinery.Status.IDLE,
    Machinery.Status.UNAVAILABLE,
}


# ---------------------------------------------------------------- accounts
class UserSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    role = serializers.CharField(read_only=True)
    full_name = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    province = serializers.CharField(read_only=True)
    district = serializers.CharField(read_only=True)
    sector = serializers.CharField(read_only=True)
    cell = serializers.CharField(read_only=True)
    address = serializers.CharField(read_only=True)


class OwnerInfoSerializer(serializers.ModelSerializer):
    """Owner contact data shown to RAB administrators."""

    full_name = serializers.CharField(source="user.profile.full_name", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.profile.phone", read_only=True)
    province = serializers.CharField(source="user.profile.province", read_only=True)
    district = serializers.CharField(source="user.profile.district", read_only=True)
    sector = serializers.CharField(source="user.profile.sector", read_only=True)
    cell = serializers.CharField(source="user.profile.cell", read_only=True)
    machinery_count = serializers.IntegerField(read_only=True)
    national_id = serializers.CharField(read_only=True)
    verification_status = serializers.CharField(read_only=True)

    class Meta:
        model = MachineryOwner
        fields = (
            "id", "full_name", "username", "email", "phone", "organization_name",
            "province", "district", "sector", "cell", "machinery_count", "created_at",
            "national_id", "verification_status",
        )


# ---------------------------------------------------------------- machinery
class MachineryCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MachineryCategory
        fields = ("id", "name", "description", "is_active")


class MachinerySerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    machinery_type_display = serializers.CharField(source="get_machinery_type_display", read_only=True)
    operational_status_display = serializers.CharField(source="get_operational_status_display", read_only=True)
    is_bookable = serializers.BooleanField(read_only=True)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        privileged = False
        if user is not None and getattr(user, "is_authenticated", False):
            if getattr(user, "is_rab_admin", lambda: False)():
                privileged = True
            elif getattr(user, "is_owner", lambda: False)() and getattr(instance.owner, "user_id", None) == user.id:
                privileged = True
        if not privileged:
            for field in ("latitude", "longitude", "gps_device_id"):
                data.pop(field, None)
        return data

    class Meta:
        model = Machinery
        fields = (
            "id", "machinery_id", "name", "category", "category_name", "machinery_type",
            "machinery_type_display", "registration_number", "description", "manufacturer",
            "model", "year_of_manufacture", "photo", "owner", "owner_name",
            "province", "district", "sector", "cell", "latitude", "longitude",
            "gps_device_id", "daily_price", "weekly_price", "hourly_price", "price_per_hectare", "is_available",
            "operational_status", "operational_status_display", "is_bookable",
            "implement_width", "verification_status", "registration_date", "updated_at",
        )
        read_only_fields = ("machinery_id", "owner", "registration_date", "updated_at", "gps_device_id")

    def validate(self, attrs):
        instance = self.instance
        province = attrs.get("province", getattr(instance, "province", ""))
        district = attrs.get("district", getattr(instance, "district", ""))
        if province and district and DISTRICT_PROVINCE.get(district) not in (None, province):
            raise serializers.ValidationError(
                {"district": f"District {district} is in {DISTRICT_PROVINCE[district]}."}
            )
        lat = attrs.get("latitude", getattr(instance, "latitude", None))
        lng = attrs.get("longitude", getattr(instance, "longitude", None))
        if (lat is None) != (lng is None):
            raise serializers.ValidationError("Give both latitude and longitude, or leave both empty.")
        status = attrs.get("operational_status")
        if status is not None:
            if status not in OWNER_FREE_STATUSES:
                raise serializers.ValidationError(
                    {"operational_status": "Owners can only set available, idle or unavailable. "
                     "Other states are set by bookings and maintenance."}
                )
            if instance and instance.has_open_maintenance() and status != instance.operational_status:
                raise serializers.ValidationError(
                    {"operational_status": "Resolve open maintenance before changing the status."}
                )
        offered = attrs.get("is_available", getattr(instance, "is_available", False))
        if offered and instance and instance.has_open_maintenance():
            raise serializers.ValidationError(
                {"is_available": "A machine with open maintenance cannot be offered for rental."}
            )
        year = attrs.get("year_of_manufacture", getattr(instance, "year_of_manufacture", None))
        if year and year > timezone.now().year + 1:
            raise serializers.ValidationError(
                {"year_of_manufacture": "Year of manufacture is in the future."}
            )
        return attrs


class MachineryAvailabilitySerializer(serializers.Serializer):
    is_available = serializers.BooleanField(required=False)
    operational_status = serializers.ChoiceField(
        choices=[(s, s) for s in OWNER_FREE_STATUSES], required=False
    )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Give is_available and/or operational_status.")
        return attrs


class RentalPriceSerializer(serializers.ModelSerializer):
    class Meta:
        model = RentalPrice
        fields = ("id", "machinery", "daily_price", "weekly_price", "effective_from", "set_by")
        read_only_fields = fields


# ---------------------------------------------------------------- tracking
class MachineryLocationSerializer(serializers.ModelSerializer):
    machinery_id = serializers.CharField(source="machinery.machinery_id", read_only=True)
    gps_device_id = serializers.SerializerMethodField()
    recorded_by_name = serializers.SerializerMethodField()
    is_outdated = serializers.BooleanField(read_only=True)
    source_display = serializers.CharField(source="get_source_display", read_only=True)

    class Meta:
        model = MachineryLocation
        fields = (
            "id", "machinery", "machinery_id", "latitude", "longitude", "timestamp",
            "source", "source_display", "gps_device_id", "recorded_by_name",
            "is_outdated",
        )
        read_only_fields = fields

    def get_gps_device_id(self, obj) -> str:
        return obj.gps_device.device_id if obj.gps_device_id else ""

    def get_recorded_by_name(self, obj) -> str:
        return obj.recorded_by.full_display_name if obj.recorded_by_id else ""


class ManualLocationSerializer(serializers.Serializer):
    machinery = serializers.PrimaryKeyRelatedField(queryset=Machinery.objects.all())
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)


class GPSLocationSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    timestamp = serializers.DateTimeField(required=False)


# ---------------------------------------------------------------- bookings
class BookingSerializer(serializers.ModelSerializer):
    machinery_id = serializers.CharField(source="machinery.machinery_id", read_only=True)
    machinery_name = serializers.CharField(source="machinery.name", read_only=True)
    machinery_district = serializers.CharField(source="machinery.district", read_only=True)
    customer_name = serializers.CharField(source="customer.user.full_display_name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    rental_type_display = serializers.CharField(source="get_rental_type_display", read_only=True)

    class Meta:
        model = Booking
        fields = (
            "id", "booking_id", "machinery", "machinery_id", "machinery_name",
            "machinery_district", "customer_name", "rental_type", "rental_type_display",
            "start_date", "end_date", "daily_price", "weekly_price", "hourly_price", "price_per_hectare", "total_amount",
            "status", "status_display", "note", "rejection_reason",
            "land_location", "land_latitude", "land_longitude", "land_area_ha",
            "hourly_price", "price_per_hectare",
            "created_at", "updated_at", "status_changed_at",
        )
        read_only_fields = fields


class BookingCreateSerializer(serializers.Serializer):
    machinery = serializers.PrimaryKeyRelatedField(queryset=Machinery.objects.all())
    rental_type = serializers.ChoiceField(choices=Booking.RentalType.choices)
    start_date = serializers.DateTimeField()
    end_date = serializers.DateTimeField()
    note = serializers.CharField(required=False, allow_blank=True, default="")
    land_location = serializers.CharField(required=False, allow_blank=True, default="")
    land_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, required=False, allow_null=True)
    land_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, required=False, allow_null=True)
    land_area_ha = serializers.DecimalField(max_digits=10, decimal_places=4, required=False, allow_null=True)
    hourly_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    price_per_hectare = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)

    def validate(self, attrs):
        if attrs["end_date"] <= attrs["start_date"]:
            raise serializers.ValidationError({"end_date": "The end date must be after the start date."})
        try:
            days, total = calculate_rental_cost(
                attrs["machinery"], attrs["rental_type"], attrs["start_date"], attrs["end_date"]
            )
        except BookingError as exc:
            raise serializers.ValidationError(str(exc))
        attrs["estimated_days"] = days
        attrs["estimated_total"] = total
        return attrs


class BookingActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)


# ---------------------------------------------------------------- maintenance
class MaintenanceSerializer(serializers.ModelSerializer):
    machinery_id = serializers.CharField(source="machinery.machinery_id", read_only=True)
    machinery_name = serializers.CharField(source="machinery.name", read_only=True)
    reported_by_name = serializers.CharField(source="reported_by.full_display_name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = MaintenanceRecord
        fields = (
            "id", "machinery", "machinery_id", "machinery_name", "reported_by_name",
            "title", "description", "status", "status_display", "resolution_notes",
            "reported_at", "updated_at", "resolved_at",
        )
        read_only_fields = fields


class MaintenanceCreateSerializer(serializers.Serializer):
    machinery = serializers.PrimaryKeyRelatedField(queryset=Machinery.objects.all())
    title = serializers.CharField(max_length=150)
    description = serializers.CharField()


class MaintenanceStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=MaintenanceRecord.Status.choices)
    resolution_notes = serializers.CharField(required=False, allow_blank=True, default="")


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("id", "booking", "amount", "method", "status", "reference", "created_at", "updated_at")
        read_only_fields = ("id", "booking", "amount", "created_at", "updated_at")


class RatingSerializer(serializers.Serializer):
    score = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class WorkSessionSerializer(serializers.ModelSerializer):
    machinery_id = serializers.CharField(source="machinery.machinery_id", read_only=True)

    class Meta:
        model = WorkSession
        fields = ("id", "machinery", "machinery_id", "booking", "start_time", "end_time", "distance_m", "estimated_area_ha", "is_active", "created_at")
        read_only_fields = ("id", "estimated_area_ha", "created_at")
