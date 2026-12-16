from django.urls import path
from . import views

app_name = "payments"

urlpatterns = [
    path("initiate/<int:booking_id>/", views.initiate, name="initiate"),
    path("mpesa/callback/", views.mpesa_callback, name="mpesa_callback"),
]
