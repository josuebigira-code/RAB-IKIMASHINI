from django.urls import path

from . import views

app_name = "tracking"

urlpatterns = [
    path("locations/", views.owner_locations, name="owner_locations"),
    path("locations/update/", views.manual_location_update, name="manual_update"),
    path("<int:pk>/gps-device/", views.issue_gps_device, name="issue_device"),
    path("<int:pk>/history/", views.location_history, name="history"),
]
