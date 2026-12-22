from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("machinery", views.MachineryViewSet, basename="machinery")
router.register("categories", views.MachineryCategoryViewSet, basename="category")
router.register("bookings", views.BookingViewSet, basename="booking")
router.register("maintenance", views.MaintenanceViewSet, basename="maintenance")
router.register("locations", views.LocationViewSet, basename="location")

urlpatterns = [
    # Authentication
    path("auth/token/", views.LoginTokenView.as_view(), name="token_obtain_pair"),
    path("auth/token/refresh/", views.RefreshTokenView.as_view(), name="token_refresh"),
    path("auth/me/", views.MeView.as_view(), name="api_me"),
    # Location endpoints (before the router so "manual/" is not read as an id)
    path("locations/manual/", views.ManualLocationView.as_view(), name="api_manual_location"),
    path("gps/location/", views.GPSLocationView.as_view(), name="api_gps_location"),
    path("machinery/nearby/", views.NearbyMachineryView.as_view(), name="api_nearby"),
    # RAB
    path("rab/dashboard/", views.RABDashboardView.as_view(), name="api_rab_dashboard"),
    path("rab/machinery/", views.RABMachineryView.as_view(), name="api_rab_machinery"),
    path("rab/owners/", views.RABOwnersView.as_view(), name="api_rab_owners"),
    path("rab/reports/", views.RABReportsView.as_view(), name="api_rab_reports"),
    # ViewSets
    path("", include(router.urls)),
]
