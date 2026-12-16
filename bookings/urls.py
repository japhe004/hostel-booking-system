from django.urls import path
from . import views

app_name = "bookings"

urlpatterns = [
    path("create/<int:room_id>/", views.create_booking, name="create"),
]
