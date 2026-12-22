from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    # Customer
    path("book/<int:pk>/", views.create, name="create"),
    path("my/", views.my_bookings, name="my_bookings"),
    path("<int:pk>/cancel/", views.customer_cancel, name="cancel"),
    path("<int:pk>/pay/", views.customer_pay, name="pay"),
    path("<int:pk>/rate/", views.customer_rate, name="rate"),
    # Owner
    path("owner/", views.owner_bookings, name="owner_list"),
    path("<int:pk>/accept/", views.owner_accept, name="accept"),
    path("<int:pk>/reject/", views.owner_reject, name="reject"),
    path("<int:pk>/start/", views.owner_start, name="start"),
    path("<int:pk>/complete/", views.owner_complete, name="complete"),
    # Shared
    path("<int:pk>/", views.booking_detail, name="detail"),
]
