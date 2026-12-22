from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="landing"),
    path("about/", views.about, name="about"),
    path("dashboard/", views.dashboard_home, name="home"),
    path("dashboard/customer/", views.customer_dashboard, name="customer"),
    path("dashboard/owner/", views.owner_dashboard, name="owner"),
    path("dashboard/rab/", views.rab_dashboard, name="rab"),
    path("dashboard/rab/machinery/", views.rab_machinery, name="rab_machinery"),
    path("dashboard/rab/status/", views.rab_status, name="rab_status"),
    path("dashboard/rab/owners/", views.rab_owners, name="rab_owners"),
    path("dashboard/rab/map/", views.rab_map, name="rab_map"),
    path("dashboard/rab/maintenance/", views.rab_maintenance, name="rab_maintenance"),
    path("dashboard/rab/bookings/", views.rab_bookings, name="rab_bookings"),
    path("dashboard/rab/reports/", views.rab_reports, name="rab_reports"),
    path("dashboard/rab/reports/export/", views.rab_reports_csv, name="rab_reports_csv"),
]
