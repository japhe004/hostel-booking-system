from django.urls import path, reverse_lazy
from django.contrib.auth.views import (
    LogoutView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.views.generic import TemplateView
from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.UserLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="accounts:logged_out"), name="logout"),
    path(
        "logged-out/",
        TemplateView.as_view(template_name="accounts/logged_out.html"),
        name="logged_out",
    ),
    path("password-reset/", PasswordResetView.as_view(template_name="accounts/password_reset.html", success_url=reverse_lazy("accounts:password_reset_done")), name="password_reset"),
    path("password-reset/done/", PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html"), name="password_reset_done"),
    path("password-reset/confirm/<uidb64>/<token>/", PasswordResetConfirmView.as_view(template_name="accounts/password_reset_confirm.html", success_url=reverse_lazy("accounts:password_reset_complete")), name="password_reset_confirm"),
    path("password-reset/complete/", PasswordResetCompleteView.as_view(template_name="accounts/password_reset_complete.html"), name="password_reset_complete"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("landlord-application/", views.landlord_application, name="landlord_application"),
    path("notifications/", views.notifications, name="notifications"),
]
