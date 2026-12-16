from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("hostels/", views.hostel_list, name="property_list"),
    path("hostels/<int:pk>/", views.hostel_detail, name="property_detail"),
    path("manage/hostels/", views.manage_hostels, name="manage_hostels"),
    path("manage/hostels/add/", views.create_hostel, name="create_hostel"),
    path("manage/hostels/<int:hostel_id>/rooms/add/", views.create_room, name="create_room"),
    path("manage/hostels/<int:hostel_id>/edit/", views.update_hostel, name="update_hostel"),
]
