from django.shortcuts import get_object_or_404
from django.db.models import Count
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.models import MachineryOwner, Message, Notification, User
from bookings.models import Booking, Payment, Rating, WorkSession
from bookings.services import (
    BookingError,
    accept_booking,
    cancel_booking,
    complete_booking,
    create_booking,
    reject_booking,
    start_booking,
)
from dashboard.stats import rab_statistics
from machinery.models import Machinery, MachineryCategory
from machinery.services import (
    bookable_machinery,
    machinery_queryset_for_search,
    nearby_machinery,
)
from maintenance.models import MaintenanceRecord
from maintenance.services import report_maintenance, update_maintenance_status
from tracking.models import GPSDevice, MachineryLocation
from tracking.services import record_location

from .permissions import IsCustomerRole, IsOwnerOrRAB, IsOwnerRole, IsRABAdmin
from .serializers import (
    BookingActionSerializer,
    BookingCreateSerializer,
    BookingSerializer,
    GPSLocationSerializer,
    MachineryAvailabilitySerializer,
    MachineryCategorySerializer,
    MachineryLocationSerializer,
    MachinerySerializer,
    PaymentSerializer,
    RatingSerializer,
    WorkSessionSerializer,
    MaintenanceCreateSerializer,
    MaintenanceSerializer,
    MaintenanceStatusSerializer,
    ManualLocationSerializer,
    OwnerInfoSerializer,
    UserSerializer,
)


# ---------------------------------------------------------------- authentication
class LoginTokenView(TokenObtainPairView):
    """JWT login. Send username and password, receive access and refresh tokens."""

    throttle_scope = "login"


class RefreshTokenView(TokenRefreshView):
    pass


class MeView(APIView):
    """Profile of the logged-in user."""

    @extend_schema(responses=UserSerializer)
    def get(self, request):
        user = request.user
        profile = user.profile
        data = {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "full_name": profile.full_name,
            "phone": profile.phone,
            "province": profile.province,
            "district": profile.district,
            "sector": profile.sector,
            "cell": profile.cell,
            "address": profile.address,
        }
        return Response(UserSerializer(data).data)


# ---------------------------------------------------------------- machinery
class MachineryViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Machinery list, detail, registration and owner updates.

    Anonymous users see only machinery offered for rental. Owners can create
    machinery, and can edit only their own machinery. No delete endpoint.
    """

    serializer_class = MachinerySerializer
    lookup_value_regex = r"\d+"

    def get_permissions(self):
        if self.action in ("create",):
            return [IsOwnerRole()]
        if self.action in ("update", "partial_update", "availability"):
            return [IsOwnerRole()]
        if self.action == "locations":
            return [IsOwnerOrRAB()]
        return [AllowAny()]

    def get_queryset(self):
        user = self.request.user
        qs = Machinery.objects.select_related("category", "owner__user__profile")
        if self.action in ("update", "partial_update", "availability"):
            # Object-level rule: owners only touch their own machines.
            if not user.is_authenticated or not user.is_owner():
                return Machinery.objects.none()
            return qs.filter(owner__user=user)
        if self.action == "locations":
            if not user.is_authenticated:
                return Machinery.objects.none()
            if user.is_rab_admin():
                return qs
            return qs.filter(owner__user=user)
        # Public read: show bookable machines to everyone else.
        if user.is_authenticated and (user.is_rab_admin() or user.is_owner()):
            return qs
        return bookable_machinery().select_related("category", "owner__user__profile")

    def filter_queryset(self, queryset):
        params = self.request.query_params
        queryset = machinery_queryset_for_search(
            queryset,
            q=params.get("q", "").strip(),
            machinery_type=params.get("machinery_type", ""),
            category=params.get("category", ""),
            province=params.get("province", ""),
            district=params.get("district", ""),
            sector=params.get("sector", ""),
            cell=params.get("cell", ""),
            owner=params.get("owner", ""),
            status=params.get("status", ""),
            max_daily_price=params.get("max_daily_price", ""),
            min_daily_price=params.get("min_daily_price", ""),
        )
        ordering = params.get("ordering")
        if ordering in ("daily_price", "-daily_price", "name", "-registration_date"):
            queryset = queryset.order_by(ordering)
        return queryset

    def perform_create(self, serializer):
        machinery = serializer.save(owner=self.request.user.owner_profile, verification_status="pending")
        from machinery.models import RentalPrice

        RentalPrice.objects.create(
            machinery=machinery,
            daily_price=machinery.daily_price,
            weekly_price=machinery.weekly_price,
            set_by=self.request.user,
        )

    @extend_schema(
        request=MachineryAvailabilitySerializer,
        responses=MachinerySerializer,
        description="Owner sets availability and free operational status for their own machine.",
    )
    @action(detail=True, methods=["patch"])
    def availability(self, request, pk=None):
        machinery = self.get_object()
        serializer = MachineryAvailabilitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        new_status = data.get("operational_status")
        if new_status:
            if not machinery.can_owner_set_status(new_status):
                raise ValidationError(
                    {"operational_status": "This status cannot be set now. Resolve open maintenance first."}
                )
            machinery.operational_status = new_status
        if "is_available" in data:
            if data["is_available"] and (
                machinery.has_open_maintenance()
                or machinery.operational_status in Machinery.BLOCKED_STATUSES
            ):
                raise ValidationError(
                    {"is_available": "This machine is blocked by maintenance or its status."}
                )
            machinery.is_available = data["is_available"]
        machinery.save()
        return Response(MachinerySerializer(machinery).data)

    @extend_schema(responses=MachineryLocationSerializer(many=True))
    @action(detail=True, methods=["get"])
    def locations(self, request, pk=None):
        machinery = self.get_object()
        qs = machinery.locations.select_related("gps_device", "recorded_by")[:100]
        return Response(MachineryLocationSerializer(qs, many=True).data)


class MachineryCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = MachineryCategory.objects.filter(is_active=True)
    serializer_class = MachineryCategorySerializer
    permission_classes = [AllowAny]
    pagination_class = None


class NearbyMachineryView(APIView):
    """Find available machinery near a point. Distance is approximate (straight line)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("lat", float, required=True, description="Latitude (-90 to 90)"),
            OpenApiParameter("lng", float, required=True, description="Longitude (-180 to 180)"),
            OpenApiParameter("radius_km", float, required=False),
            OpenApiParameter("machinery_type", str, required=False),
            OpenApiParameter("category", int, required=False),
            OpenApiParameter("max_daily_price", float, required=False),
        ],
        responses=dict,
        description="Returns available machinery ordered by approximate straight-line distance.",
    )
    def get(self, request):
        params = request.query_params
        lat, lng = params.get("lat"), params.get("lng")
        if lat in (None, "") or lng in (None, ""):
            raise ValidationError({"detail": "lat and lng query parameters are required."})
        try:
            lat_f, lng_f = float(lat), float(lng)
        except ValueError:
            raise ValidationError({"detail": "lat and lng must be numbers."})
        if not (-90 <= lat_f <= 90) or not (-180 <= lng_f <= 180):
            raise ValidationError({"detail": "Coordinates are out of range."})

        results = nearby_machinery(
            lat_f,
            lng_f,
            radius_km=params.get("radius_km"),
            machinery_type=params.get("machinery_type"),
            category_id=params.get("category"),
            max_daily_price=params.get("max_daily_price"),
            sector=params.get("sector"),
            date=params.get("date"),
        )
        data = []
        for item in results[:100]:
            m = item["machinery"]
            owner_profile = m.owner.user.profile
            data.append(
                {
                    "id": m.pk,
                    "machinery_id": m.machinery_id,
                    "name": m.name,
                    "machinery_type": m.machinery_type,
                    "machinery_type_display": m.get_machinery_type_display(),
                    "category": m.category.name,
                    "photo": request.build_absolute_uri(m.photo.url) if m.photo else None,
                    "distance_km": item["distance_km"],
                    "distance_note": "Approximate straight-line distance, not road distance.",
                    "district": m.district,
                    "province": m.province,
                    "approx_lat": round(float(m.latitude), 2),
                    "approx_lng": round(float(m.longitude), 2),
                    "daily_price": str(m.daily_price),
                    "weekly_price": str(m.weekly_price),
                    # General area only. Exact coordinates are not public.
                    "owner_name": m.owner.display_name,
                    "owner_phone": owner_profile.phone,
                    "url": request.build_absolute_uri(m.get_absolute_url()),
                }
            )
        return Response(
            {
                "count": len(data),
                "origin": {"lat": lat_f, "lng": lng_f},
                "distance_note": "Distances are approximate straight-line distances in km.",
                "results": data,
            }
        )


# ---------------------------------------------------------------- locations
class LocationViewSet(viewsets.ReadOnlyModelViewSet):
    """Location history. Owners see their own machines; RAB sees all."""

    serializer_class = MachineryLocationSerializer
    permission_classes = [IsOwnerOrRAB]

    def get_queryset(self):
        user = self.request.user
        qs = MachineryLocation.objects.select_related("machinery", "gps_device", "recorded_by")
        if not user.is_authenticated:
            return qs.none()
        if user.is_rab_admin():
            pass
        else:
            qs = qs.filter(machinery__owner__user=user)
        machine = self.request.query_params.get("machinery")
        if machine:
            qs = qs.filter(machinery_id=machine)
        return qs


class ManualLocationView(APIView):
    """Owner submits a manual location update for their own machine."""

    permission_classes = [IsOwnerRole]

    @extend_schema(request=ManualLocationSerializer, responses=MachineryLocationSerializer)
    def post(self, request):
        serializer = ManualLocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        machinery = serializer.validated_data["machinery"]
        if machinery.owner.user_id != request.user.id:
            raise PermissionDenied("You can only update locations of your own machinery.")
        try:
            location = record_location(
                machinery,
                serializer.validated_data["latitude"],
                serializer.validated_data["longitude"],
                source=MachineryLocation.Source.MANUAL,
                recorded_by=request.user,
            )
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)})
        return Response(MachineryLocationSerializer(location).data, status=status.HTTP_201_CREATED)


class GPSLocationView(APIView):
    """Authenticated endpoint for physical GPS tracking devices.

    Headers:
        X-GPS-Device-Id: device identifier issued by the system
        X-GPS-Device-Key: device API key (shown once when the device is issued)

    Body: {"latitude": ..., "longitude": ..., "timestamp": optional ISO 8601}
    """

    authentication_classes = []  # device credentials, not user sessions
    permission_classes = [AllowAny]
    throttle_scope = "gps"

    @extend_schema(request=GPSLocationSerializer, responses=MachineryLocationSerializer)
    def post(self, request):
        device_id = request.headers.get("X-GPS-Device-Id", "").strip()
        device_key = request.headers.get("X-GPS-Device-Key", "").strip()
        if not device_id or not device_key:
            return Response(
                {"detail": "Device credentials are missing. Send X-GPS-Device-Id and X-GPS-Device-Key headers."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        device = GPSDevice.objects.select_related("machinery").filter(
            device_id=device_id, is_active=True
        ).first()
        if device is None or not device.check_key(device_key):
            return Response({"detail": "Invalid device credentials."}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = GPSLocationSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        try:
            location = record_location(
                device.machinery,
                serializer.validated_data["latitude"],
                serializer.validated_data["longitude"],
                source=MachineryLocation.Source.GPS,
                gps_device=device,
                timestamp=serializer.validated_data.get("timestamp"),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(MachineryLocationSerializer(location).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------- bookings
class BookingViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Bookings for the logged-in user.

    Customers see and create their own bookings. Owners see bookings for their
    own machinery and can accept, reject, start and complete them.
    RAB administrators can see all bookings.
    """

    serializer_class = BookingSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsCustomerRole()]
        if self.action in ("accept", "reject", "start", "complete"):
            return [IsOwnerRole()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = Booking.objects.select_related(
            "machinery", "machinery__owner__user__profile", "customer__user__profile"
        )
        if not user.is_authenticated:
            return qs.none()
        if user.is_rab_admin():
            pass
        elif user.is_owner():
            qs = qs.filter(machinery__owner__user=user)
        else:
            qs = qs.filter(customer__user=user)
        booking_status = self.request.query_params.get("status")
        if booking_status:
            qs = qs.filter(status=booking_status)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = BookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            booking = create_booking(
                data["machinery"].pk,
                request.user.customer_profile,
                data["rental_type"],
                data["start_date"],
                data["end_date"],
                data.get("note", ""),
                land_location=data.get("land_location", ""),
                land_latitude=data.get("land_latitude"),
                land_longitude=data.get("land_longitude"),
                land_area_ha=data.get("land_area_ha"),
            )
        except BookingError as exc:
            raise ValidationError({"detail": str(exc)})
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)

    def _owner_booking(self, request, pk):
        booking = self.get_object()
        if booking.machinery.owner.user_id != request.user.id:
            raise PermissionDenied("You can only manage bookings of your own machinery.")
        return booking

    def _action(self, request, fn, *args, **kwargs):
        try:
            booking = fn(*args, **kwargs)
        except BookingError as exc:
            raise ValidationError({"detail": str(exc)})
        except PermissionError as exc:
            raise PermissionDenied(str(exc))
        return Response(BookingSerializer(booking).data)

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        booking = self._owner_booking(request, pk)
        return self._action(request, accept_booking, booking, request.user)

    @extend_schema(request=BookingActionSerializer, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        booking = self._owner_booking(request, pk)
        serializer = BookingActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._action(request, reject_booking, booking, request.user, serializer.validated_data["reason"])

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        return self._action(request, cancel_booking, booking, request.user)

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        booking = self._owner_booking(request, pk)
        return self._action(request, start_booking, booking, request.user)

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        booking = self._owner_booking(request, pk)
        return self._action(request, complete_booking, booking, request.user)


# ---------------------------------------------------------------- maintenance
class MaintenanceViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Maintenance records. Owners manage their own machinery's records; RAB monitors all."""

    serializer_class = MaintenanceSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsOwnerRole()]
        if self.action == "update_status":
            return [IsOwnerRole()]
        return [IsOwnerOrRAB()]

    def get_queryset(self):
        user = self.request.user
        qs = MaintenanceRecord.objects.select_related(
            "machinery", "machinery__owner__user", "reported_by__profile"
        )
        if not user.is_authenticated:
            return qs.none()
        if not user.is_rab_admin():
            qs = qs.filter(machinery__owner__user=user)
        record_status = self.request.query_params.get("status")
        if record_status:
            qs = qs.filter(status=record_status)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = MaintenanceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        machinery = data["machinery"]
        if machinery.owner.user_id != request.user.id:
            raise PermissionDenied("You can only report problems for your own machinery.")
        record = report_maintenance(machinery, request.user, data["title"], data["description"])
        return Response(MaintenanceSerializer(record).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=MaintenanceStatusSerializer, responses=MaintenanceSerializer)
    @action(detail=True, methods=["patch"], url_path="status")
    def update_status(self, request, pk=None):
        record = self.get_object()
        if record.machinery.owner.user_id != request.user.id:
            raise PermissionDenied("You can only update records of your own machinery.")
        serializer = MaintenanceStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = update_maintenance_status(
                record,
                serializer.validated_data["status"],
                serializer.validated_data.get("resolution_notes", ""),
            )
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)})
        return Response(MaintenanceSerializer(record).data)


# ---------------------------------------------------------------- RAB
class RABDashboardView(APIView):
    permission_classes = [IsRABAdmin]

    @extend_schema(responses=dict, description="Nationwide RAB dashboard statistics.")
    def get(self, request):
        return Response(rab_statistics())


class RABMachineryView(APIView):
    """Nationwide machinery monitoring for RAB administrators."""

    permission_classes = [IsRABAdmin]

    @extend_schema(responses=MachinerySerializer(many=True))
    def get(self, request):
        params = request.query_params
        qs = Machinery.objects.select_related("category", "owner__user__profile")
        qs = machinery_queryset_for_search(
            qs,
            q=params.get("q", ""),
            machinery_type=params.get("machinery_type", ""),
            district=params.get("district", ""),
            province=params.get("province", ""),
            status=params.get("status", ""),
        )
        return Response(MachinerySerializer(qs[:500], many=True).data)


class RABOwnersView(APIView):
    permission_classes = [IsRABAdmin]

    @extend_schema(responses=OwnerInfoSerializer(many=True))
    def get(self, request):
        owners = MachineryOwner.objects.select_related("user__profile").annotate(
            machinery_count=Count("machinery")
        )
        return Response(OwnerInfoSerializer(owners, many=True).data)


class RABReportsView(APIView):
    """Aggregated report data for RAB administrators."""

    permission_classes = [IsRABAdmin]

    @extend_schema(responses=dict)
    def get(self, request):
        stats = rab_statistics()
        return Response(
            {
                "generated_at": timezone.now().isoformat(),
                "summary": {
                    "total_machinery": stats["total_machinery"],
                    "total_owners": stats["total_owners"],
                    "total_customers": stats["total_customers"],
                    "available_machinery": stats["available_machinery"],
                    "total_bookings": stats["total_bookings"],
                    "pending_bookings": stats["pending_bookings"],
                    "confirmed_bookings": stats["confirmed_bookings"],
                    "completed_bookings": stats["completed_bookings"],
                    "open_maintenance": stats["open_maintenance"],
                },
                "machinery_by_district": stats["by_district"],
                "machinery_by_province": stats["by_province"],
                "machinery_by_type": stats["by_type"],
            }
        )


# ---------------------------------------------------------------- RAB verification
from django.shortcuts import get_object_or_404 as _go4

class RABVerifyMachineryView(APIView):
    permission_classes = [IsRABAdmin]

    def post(self, request, pk):
        machinery = _go4(Machinery, pk=pk)
        new_status = request.data.get("verification_status", "verified")
        if new_status not in ("pending", "verified", "rejected"):
            raise ValidationError({"verification_status": "Invalid value."})
        machinery.verification_status = new_status
        machinery.verified_at = timezone.now() if new_status == "verified" else machinery.verified_at
        machinery.verified_by = request.user if new_status == "verified" else machinery.verified_by
        machinery.save(update_fields=["verification_status", "verified_at", "verified_by", "updated_at"])
        from .serializers import MachinerySerializer
        return Response(MachinerySerializer(machinery, context={"request": request}).data)


class RABVerifyOwnerView(APIView):
    permission_classes = [IsRABAdmin]

    def post(self, request, pk):
        owner = _go4(MachineryOwner, pk=pk)
        new_status = request.data.get("verification_status", "verified")
        if new_status not in ("pending", "verified", "rejected"):
            raise ValidationError({"verification_status": "Invalid value."})
        owner.verification_status = new_status
        owner.verified_at = timezone.now() if new_status == "verified" else owner.verified_at
        owner.verified_by = request.user if new_status == "verified" else owner.verified_by
        owner.save(update_fields=["verification_status", "verified_at", "verified_by"])
        from .serializers import OwnerInfoSerializer
        return Response(OwnerInfoSerializer(owner).data)


# ---------------------------------------------------------------- simulated payment
class BookingPayView(APIView):
    permission_classes = [IsCustomerRole]

    def post(self, request, pk):
        booking = get_object_or_404(Booking, pk=pk)
        if booking.customer.user_id != request.user.id:
            raise PermissionDenied("You can only pay for your own bookings.")
        if booking.status not in (Booking.Status.CONFIRMED, Booking.Status.ONGOING, Booking.Status.COMPLETED):
            raise ValidationError({"detail": "Payment is allowed only for confirmed or completed bookings."})
        payment, created = Payment.objects.get_or_create(
            booking=booking,
            defaults={"amount": booking.total_amount, "method": request.data.get("method", "mobile_money"), "status": "pending"},
        )
        payment.status = "completed"
        payment.method = request.data.get("method", payment.method)
        payment.reference = request.data.get("reference", payment.reference or ("SIM-" + booking.booking_id))
        payment.save()
        Notification.objects.create(
            user=booking.customer.user,
            title="Payment received",
            message="Simulated payment of %s RWF for booking %s was completed." % (payment.amount, booking.booking_id),
            channel="sms",
        )
        from .serializers import PaymentSerializer
        return Response(PaymentSerializer(payment).data)


# ---------------------------------------------------------------- customer rating
class BookingRateView(APIView):
    permission_classes = [IsCustomerRole]

    def post(self, request, pk):
        booking = get_object_or_404(Booking, pk=pk)
        if booking.customer.user_id != request.user.id:
            raise PermissionDenied("You can only rate your own bookings.")
        if booking.status != Booking.Status.COMPLETED:
            raise ValidationError({"detail": "You can rate a booking only after it is completed."})
        serializer = RatingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rating, created = Rating.objects.update_or_create(
            booking=booking,
            defaults={
                "customer": request.user.customer_profile,
                "score": serializer.validated_data["score"],
                "comment": serializer.validated_data.get("comment", ""),
            },
        )
        return Response({"id": rating.id, "score": rating.score, "comment": rating.comment})


# ---------------------------------------------------------------- work sessions
class WorkSessionStartView(APIView):
    permission_classes = [IsOwnerRole]

    def post(self, request):
        machinery_pk = request.data.get("machinery")
        booking_pk = request.data.get("booking")
        machinery = get_object_or_404(Machinery, pk=machinery_pk)
        if machinery.owner.user_id != request.user.id:
            raise PermissionDenied("You can only start work on your own machinery.")
        booking = None
        if booking_pk:
            booking = get_object_or_404(Booking, pk=booking_pk)
        session = WorkSession.objects.create(
            machinery=machinery,
            booking=booking,
            start_time=timezone.now(),
            is_active=True,
        )
        from .serializers import WorkSessionSerializer
        return Response(WorkSessionSerializer(session).data, status=status.HTTP_201_CREATED)


class WorkSessionStopView(APIView):
    permission_classes = [IsOwnerRole]

    def post(self, request, pk):
        session = get_object_or_404(WorkSession, pk=pk)
        if session.machinery.owner.user_id != request.user.id:
            raise PermissionDenied("You can only stop your own work sessions.")
        distance = request.data.get("distance_m")
        session.stop(end_time=timezone.now(), distance_m=distance)
        from .serializers import WorkSessionSerializer
        return Response(WorkSessionSerializer(session).data)


# ---------------------------------------------------------------- messages
class MessageListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Message.objects.filter(recipient=request.user).order_by("-created_at")
        data = [
            {"id": m.id, "subject": m.subject, "body": m.body, "sender": m.sender.username,
             "created_at": m.created_at, "is_read": m.is_read}
            for m in qs[:100]
        ]
        return Response({"results": data})


class MessageSendView(APIView):
    permission_classes = [IsRABAdmin]

    def post(self, request):
        recipient_id = request.data.get("recipient")
        recipient = get_object_or_404(User, pk=recipient_id)
        subject = (request.data.get("subject") or "").strip()
        body = (request.data.get("body") or "").strip()
        if not subject or not body:
            raise ValidationError({"detail": "Subject and body are required."})
        msg = Message.objects.create(sender=request.user, recipient=recipient, subject=subject, body=body)
        Notification.objects.create(
            user=recipient,
            title=subject,
            message=body,
            channel="sms",
        )
        return Response({"id": msg.id, "subject": msg.subject})


# ---------------------------------------------------------------- notifications
class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Notification.objects.filter(user=request.user).order_by("-created_at")
        data = [{"id": n.id, "title": n.title, "message": n.message, "channel": n.channel,
                 "created_at": n.created_at, "is_read": n.is_read} for n in qs[:100]]
        return Response({"results": data})


# ---------------------------------------------------------------- cultivated land estimate
class CultivatedLandReportView(APIView):
    permission_classes = [IsRABAdmin]

    def get(self, request):
        from django.db.models import Sum
        qs = WorkSession.objects.filter(estimated_area_ha__isnull=False)
        district = request.query_params.get("district")
        if district:
            qs = qs.filter(machinery__district=district)
        year = request.query_params.get("year")
        if year:
            qs = qs.filter(start_time__year=year)
        total = qs.aggregate(total=Sum("estimated_area_ha"))["total"] or 0
        by_machine = list(
            qs.values("machinery__machinery_id", "machinery__name", "machinery__district")
            .annotate(area=Sum("estimated_area_ha"))
            .order_by("-area")[:50]
        )
        return Response({"total_estimated_area_ha": total, "by_machine": by_machine})
