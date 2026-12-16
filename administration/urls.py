from django.urls import path
from . import views

app_name = "administration"

urlpatterns = [
    path("dashboard/", views.admin_dashboard, name="dashboard"),
    path("students/", views.students, name="students"),
    path("students/<int:pk>/<str:action>/", views.student_action, name="student_action"),
    path("landlords/", views.review_landlords, name="review_landlords"),
    path(
        "landlord-applications/<int:pk>/",
        views.landlord_application_detail,
        name="landlord_application_detail",
    ),
    path(
        "landlord-applications/<int:pk>/documents/<str:document>/",
        views.landlord_document,
        name="landlord_document",
    ),
    path("landlords/<int:pk>/delete/", views.delete_landlord, name="delete_landlord"),
    path(
        "landlords/<int:pk>/<str:status>/",
        views.set_landlord_status,
        name="landlord_status",
    ),
    path("hostels/", views.review_hostels, name="review_hostels"),
    path("hostels/<int:pk>/review/", views.hostel_detail, name="hostel_detail"),
    path("hostels/<int:pk>/<str:action>/", views.approve_hostel, name="hostel_action"),
    path("bookings/", views.bookings, name="bookings"),
    path("financials/", views.financials, name="financials"),
    path(
        "withdrawals/<int:pk>/<str:action>/",
        views.withdrawal_action,
        name="withdrawal_action",
    ),
    path("disputes/", views.disputes, name="disputes"),
    path("disputes/<int:pk>/resolve/", views.resolve_dispute, name="resolve_dispute"),
    path("reports/", views.reports, name="reports"),
    path("reports/<int:pk>/review/", views.review_report, name="review_report"),
]
