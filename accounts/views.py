from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.shortcuts import redirect, render
from django.contrib import messages
from django.utils import timezone
from .forms import LandlordApplicationForm, RegistrationForm
from .models import (
    LandlordApplication,
    LandlordApplicationEvent,
    User,
    UserNotification,
    notify_administrators,
)
from properties.models import Hostel
from bookings.models import Booking
from payments.models import Withdrawal


class UserLoginView(LoginView):
    template_name = "accounts/login.html"


def register(request):
    if request.method == "POST":
        form = RegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                if user.is_landlord():
                    application = user.landlord_application
                    application.national_id = form.cleaned_data.get("national_id", "")
                    application.hostel_name = form.cleaned_data.get("hostel_name", "")
                    application.county = form.cleaned_data.get("county", "")
                    application.location = form.cleaned_data.get("location", "")
                    application.ownership_information = form.cleaned_data.get("ownership_information", "")
                    application.identity_document = form.cleaned_data.get("identity_document") or ""
                    application.ownership_document = form.cleaned_data.get("ownership_document") or ""
                    application.save()
            login(request, user)
            if user.is_landlord():
                messages.success(request, "Your landlord application has been submitted for review.")
            else:
                messages.success(request, "Account created successfully.")
            return redirect("accounts:dashboard")
    else:
        form = RegistrationForm()
    return render(request, "accounts/register.html", {"form": form})


@login_required
def dashboard(request):
    user = request.user
    if user.is_suspended:
        messages.error(request, "Your account is suspended.")
    if user.is_admin():
        return redirect("administration:dashboard")
    if user.is_landlord():
        if user.landlord_status != user.LandlordStatus.APPROVED:
            application = LandlordApplication.objects.filter(applicant=user).first()
            return render(
                request,
                "dashboards/landlord_pending.html",
                {"application": application},
            )
        hostels = Hostel.objects.filter(landlord=user)
        landlord_bookings = Booking.objects.filter(hostel__landlord=user)
        context = {
            "hostels": hostels,
            "bookings": landlord_bookings,
            "confirmed_bookings": landlord_bookings.filter(status=Booking.Status.CONFIRMED).count(),
            "withdrawals": Withdrawal.objects.filter(landlord=user),
            "pending_withdrawals": Withdrawal.objects.filter(landlord=user, status=Withdrawal.Status.PENDING).count(),
            "published_count": hostels.filter(verification_status=Hostel.Verification.APPROVED, is_published=True).count(),
        }
        return render(request, "dashboards/landlord.html", context)
    student_bookings = Booking.objects.filter(student=user).select_related("hostel", "room")
    context = {
        "bookings": student_bookings,
        "confirmed_count": student_bookings.filter(status=Booking.Status.CONFIRMED).count(),
    }
    return render(request, "dashboards/student.html", context)


@login_required
def landlord_application(request):
    if not request.user.is_landlord():
        messages.error(request, "This page is for landlord accounts.")
        return redirect("accounts:dashboard")
    application, _ = LandlordApplication.objects.get_or_create(applicant=request.user)
    if request.method == "POST":
        form = LandlordApplicationForm(request.POST, request.FILES, instance=application)
        if form.is_valid():
            with transaction.atomic():
                previous_status = request.user.landlord_status
                application = form.save()
                if previous_status == User.LandlordStatus.INFORMATION_REQUESTED:
                    request.user.landlord_status = User.LandlordStatus.PENDING
                    request.user.save(update_fields=["landlord_status"])
                    application.information_request = ""
                    application.rejection_reason = ""
                    application.save(update_fields=["information_request", "rejection_reason", "updated_at"])
                    LandlordApplicationEvent.objects.create(
                        application=application,
                        actor=request.user,
                        previous_status=previous_status,
                        status=User.LandlordStatus.PENDING,
                        note="Requested information submitted; application returned to review.",
                    )
                    notify_administrators(
                        "Landlord application resubmitted",
                        f"{request.user.get_full_name() or request.user.username} supplied requested information.",
                        f"/administration/landlord-applications/{request.user.pk}/",
                    )
                messages.success(request, "Your landlord application information has been saved.")
            return redirect("accounts:dashboard")
    else:
        form = LandlordApplicationForm(instance=application)
    return render(request, "accounts/landlord_application.html", {
        "form": form,
        "application": application,
    })


@login_required
def notifications(request):
    user_notifications = UserNotification.objects.filter(recipient=request.user)
    if request.method == "POST":
        user_notifications.filter(read_at__isnull=True).update(read_at=timezone.now())
        return redirect("accounts:notifications")
    return render(
        request,
        "accounts/notifications.html",
        {"notifications": user_notifications},
    )
