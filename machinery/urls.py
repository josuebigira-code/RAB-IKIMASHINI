from django.urls import path

from . import views

app_name = "machinery"

urlpatterns = [
    # Public
    path("", views.machinery_list, name="list"),
    path("<int:pk>/", views.machinery_detail, name="detail"),
    path("nearby/", views.nearby_machinery_page, name="nearby"),
    path("search/", views.search_machinery, name="search"),
    # Owner
    path("owner/", views.owner_machinery_list, name="owner_list"),
    path("owner/register/", views.machinery_create, name="create"),
    path("owner/<int:pk>/edit/", views.machinery_edit, name="edit"),
    path("owner/<int:pk>/toggle-availability/", views.machinery_toggle_availability, name="toggle_availability"),
    path("owner/map/", views.owner_map, name="owner_map"),
]
