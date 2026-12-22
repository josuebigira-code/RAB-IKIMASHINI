from django.urls import path

from . import views

app_name = "maintenance"

urlpatterns = [
    path("", views.maintenance_list, name="list"),
    path("report/", views.maintenance_create, name="create"),
    path("<int:pk>/update/", views.maintenance_update, name="update"),
]
