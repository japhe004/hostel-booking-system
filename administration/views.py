from functools import wraps
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Count, DecimalField, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.forms import LandlordReviewForm
from accounts.models import (
    LandlordApplication,
    LandlordApplicationEvent,
    LandlordRemovalEvent,
    User,
    UserNotification,
    notify_user,
)
from bookings.models import Booking, BookingDispute
from payments.models import Payment, Withdrawal
from properties.models import Hostel, HostelImage, HostelReviewEvent, PropertyReport
from .forms import DisputeReviewForm, HostelReviewForm, PropertyReportReviewForm


def admin_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_admin():
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def _page(queryset, request, per_page=15):
    return Paginator(queryset, per_page).get_page(request.GET.get("page"))


def _landlord_status_update(landlord, actor, status, note=""):
    if landlord.pk == actor.pk:
        raise PermissionDenied("Administrators cannot approve their own landlord application.")
    if status not in {
        User.LandlordStatus.APPROVED,
        User.LandlordStatus.REJECTED,
        User.LandlordStatus.INFORMATION_REQUESTED,
        User.LandlordStatus.SUSPENDED,
    }:
        raise ValueError("Invalid landlord application status.")
    if status in {User.LandlordStatus.REJECTED, User.LandlordStatus.INFORMATION_REQUESTED} and not note.strip():
        raise ValueError("A reason is required for this decision.")

    with transaction.atomic():
        locked_landlord = User.objects.select_for_update().get(pk=landlord.pk)
        application, _ = LandlordApplication.objects.get_or_create(applicant=locked_landlord)
        previous_status = locked_landlord.landlord_status
        locked_landlord.landlord_status = status
        locked_landlord.is_suspended = status == User.LandlordStatus.SUSPENDED
        locked_landlord.is_active = status != User.LandlordStatus.SUSPENDED
        locked_landlord.save(update_fields=["landlord_status", "is_suspended", "is_active"])
        application.reviewed_by = actor
        application.reviewed_at = timezone.now()
        if status == User.LandlordStatus.APPROVED:
            application.rejection_reason = ""
            application.information_request = ""
            title = "Landlord application approved"
            body = "Your landlord account is approved. You can now submit hostel listings for review."
        elif status == User.LandlordStatus.REJECTED:
            application.rejection_reason = note.strip()
            application.information_request = ""
            title = "Landlord application not approved"
            body = f"Your application was not approved. Reason: {note.strip()}"
        elif status == User.LandlordStatus.INFORMATION_REQUESTED:
            application.information_request = note.strip()
            application.rejection_reason = ""
            title = "More information requested"
            body = f"Please update your landlord application: {note.strip()}"
        else:
            application.information_request = ""
            title = "Landlord account suspended"
            body = note.strip() or "Your landlord access has been suspended. Please contact support."
        application.save(
            update_fields=[
                "reviewed_by",
                "reviewed_at",
                "rejection_reason",
                "information_request",
                "updated_at",
            ]
        )
        LandlordApplicationEvent.objects.create(
            application=application,
            actor=actor,
            previous_status=previous_status,
            status=status,
            note=note.strip(),
        )
        notify_user(locked_landlord, title, body, "/accounts/dashboard/")
    return locked_landlord


def _hostel_status_update(hostel, actor, action, note=""):
    action_status = {
        "approve": Hostel.Verification.APPROVED,
        "reject": Hostel.Verification.REJECTED,
        "request_information": Hostel.Verification.INFORMATION_REQUESTED,
        "suspend": Hostel.Verification.SUSPENDED,
    }
    if action not in action_status:
        raise ValueError("Invalid hostel action.")
    if action in {"reject", "request_information"} and not note.strip():
        raise ValueError("A review reason or correction request is required.")
    with transaction.atomic():
        hostel = Hostel.objects.select_for_update().select_related("landlord").get(pk=hostel.pk)
        if action == "approve" and hostel.landlord.landlord_status != User.LandlordStatus.APPROVED:
            raise ValueError("Approve the landlord application before approving this hostel.")
        previous_status = hostel.verification_status
        hostel.verification_status = action_status[action]
        hostel.is_published = action == "approve"
        hostel.review_note = note.strip()
        hostel.save(update_fields=["verification_status", "is_published", "review_note"])
        HostelReviewEvent.objects.create(
            hostel=hostel,
            actor=actor,
            previous_status=previous_status,
            status=hostel.verification_status,
            note=note.strip(),
        )
    if action == "approve":
        title = "Hostel listing approved"
        body = f"Your listing “{hostel.name}” is approved and is now visible to students."
    elif action == "request_information":
        title = "Hostel listing corrections requested"
        body = f"Please update “{hostel.name}”: {note.strip()}"
    else:
        title = "Hostel listing not approved"
        body = f"Your listing “{hostel.name}” was not approved. Reason: {note.strip()}"
    notify_user(hostel.landlord, title, body, "/properties/manage/hostels/")
    return hostel


@login_required
@admin_required
def admin_dashboard(request):
    students = User.objects.filter(role=User.Role.STUDENT, is_superuser=False)
    landlords = User.objects.filter(role=User.Role.LANDLORD)
    successful_payments = Payment.objects.filter(status=Payment.Status.SUCCESS)
    pending_withdrawals = Withdrawal.objects.filter(status=Withdrawal.Status.PENDING)
    open_disputes = BookingDispute.objects.exclude(status=BookingDispute.Status.RESOLVED)
    open_reports = PropertyReport.objects.filter(status=PropertyReport.Status.OPEN)
    pending_landlords = landlords.filter(landlord_status=User.LandlordStatus.PENDING)
    pending_hostels = Hostel.objects.filter(verification_status=Hostel.Verification.PENDING)

    context = {
        "total_students": students.count(),
        "total_landlords": landlords.count(),
        "pending_landlords": pending_landlords.count(),
        "approved_landlords": landlords.filter(landlord_status=User.LandlordStatus.APPROVED).count(),
        "rejected_landlords": landlords.filter(landlord_status=User.LandlordStatus.REJECTED).count(),
        "information_requested_landlords": landlords.filter(
            landlord_status=User.LandlordStatus.INFORMATION_REQUESTED,
        ).count(),
        "total_hostels": Hostel.objects.count(),
        "pending_hostels": pending_hostels.count(),
        "approved_hostels": Hostel.objects.filter(
            verification_status=Hostel.Verification.APPROVED,
            is_published=True,
        ).count(),
        "total_bookings": Booking.objects.count(),
        "confirmed_bookings": Booking.objects.filter(status=Booking.Status.CONFIRMED).count(),
        "total_payments": successful_payments.aggregate(total=Sum("amount"))["total"] or 0,
        "payment_count": successful_payments.count(),
        "commission_earned": successful_payments.aggregate(total=Sum("commission"))["total"] or 0,
        "pending_withdrawals": pending_withdrawals.count(),
        "pending_withdrawal_amount": pending_withdrawals.aggregate(total=Sum("amount"))["total"] or 0,
        "open_disputes": open_disputes.count(),
        "open_reports": open_reports.count(),
        "reviewed_reports": PropertyReport.objects.exclude(status=PropertyReport.Status.OPEN).count(),
        "resolved_disputes": BookingDispute.objects.filter(status=BookingDispute.Status.RESOLVED).count(),
        "pending_actions": (
            pending_landlords.count()
            + pending_hostels.count()
            + pending_withdrawals.count()
            + open_disputes.count()
            + open_reports.count()
        ),
        "recent_registrations": User.objects.exclude(is_superuser=True).order_by("-date_joined")[:6],
        "landlord_applications": LandlordApplication.objects.filter(
            applicant__landlord_status__in=[
                User.LandlordStatus.PENDING,
                User.LandlordStatus.INFORMATION_REQUESTED,
            ]
        ).select_related("applicant").order_by("-updated_at")[:6],
        "hostel_applications": pending_hostels.select_related("landlord")[:6],
        "recent_bookings": Booking.objects.select_related(
            "student", "hostel",
        ).order_by("-created_at")[:6],
        "recent_transactions": successful_payments.select_related(
            "student", "landlord", "booking",
        ).order_by("-paid_at", "-created_at")[:6],
        "recent_notifications": UserNotification.objects.filter(
            recipient=request.user,
        )[:5],
        "unread_notifications": UserNotification.objects.filter(
            recipient=request.user, read_at__isnull=True,
        ).count(),
    }
    return render(request, "dashboards/admin.html", context)


@login_required
@admin_required
def students(request):
    queryset = User.objects.filter(role=User.Role.STUDENT, is_superuser=False)
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
            | Q(phone__icontains=query)
        )
    return render(request, "administration/students.html", {
        "page_obj": _page(queryset.order_by("-date_joined"), request),
        "query": query,
    })


@login_required
@admin_required
@require_POST
def student_action(request, pk, action):
    student = get_object_or_404(User, pk=pk, role=User.Role.STUDENT, is_superuser=False)
    if action not in {"suspend", "reactivate"}:
        messages.error(request, "Invalid student account action.")
        return redirect("administration:students")
    student.is_suspended = action == "suspend"
    student.is_active = action != "suspend"
    student.save(update_fields=["is_suspended", "is_active"])
    notify_user(
        student,
        "Student account updated",
        "Your account has been suspended." if student.is_suspended else "Your account has been reactivated.",
        "/accounts/dashboard/",
    )
    messages.success(request, f"Student account {action}d.")
    return redirect("administration:students")


@login_required
@admin_required
def review_landlords(request):
    queryset = User.objects.filter(role=User.Role.LANDLORD).select_related(
        "landlord_application",
    )
    status = request.GET.get("status", "")
    valid_statuses = {choice[0] for choice in User.LandlordStatus.choices}
    if status in valid_statuses:
        queryset = queryset.filter(landlord_status=status)
    else:
        status = ""
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
            | Q(phone__icontains=query)
            | Q(landlord_application__hostel_name__icontains=query)
            | Q(landlord_application__county__icontains=query)
            | Q(landlord_application__location__icontains=query)
        )
    sort = request.GET.get("sort")
    if sort == "oldest":
        queryset = queryset.order_by("date_joined")
    elif sort == "name":
        queryset = queryset.order_by("last_name", "first_name", "username")
    else:
        queryset = queryset.order_by("-date_joined")
    return render(request, "administration/landlords.html", {
        "page_obj": _page(queryset, request),
        "query": query,
        "status": status,
        "statuses": User.LandlordStatus.choices,
        "status_counts": {
            value: User.objects.filter(role=User.Role.LANDLORD, landlord_status=value).count()
            for value, label in User.LandlordStatus.choices
        },
    })


@login_required
@admin_required
def landlord_application_detail(request, pk):
    application = get_object_or_404(
        LandlordApplication.objects.select_related("applicant", "reviewed_by").prefetch_related(
            "history__actor",
        ),
        applicant_id=pk,
    )
    form = LandlordReviewForm()
    if request.method == "POST":
        form = LandlordReviewForm(request.POST)
        if form.is_valid():
            action = form.cleaned_data["action"]
            status = {
                LandlordReviewForm.Action.APPROVE: User.LandlordStatus.APPROVED,
                LandlordReviewForm.Action.REJECT: User.LandlordStatus.REJECTED,
                LandlordReviewForm.Action.REQUEST_INFORMATION: User.LandlordStatus.INFORMATION_REQUESTED,
                LandlordReviewForm.Action.SUSPEND: User.LandlordStatus.SUSPENDED,
            }[action]
            try:
                _landlord_status_update(
                    application.applicant,
                    request.user,
                    status,
                    form.cleaned_data["note"],
                )
            except ValueError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, "Landlord application updated.")
                return redirect("administration:landlord_application_detail", pk=pk)
    return render(request, "administration/landlord_detail.html", {
        "application": application,
        "form": form,
    })


@login_required
@admin_required
def landlord_document(request, pk, document):
    application = get_object_or_404(LandlordApplication, applicant_id=pk)
    if document not in {"identity_document", "ownership_document"}:
        raise Http404
    uploaded_file = getattr(application, document)
    if not uploaded_file:
        raise Http404
    return FileResponse(
        uploaded_file.open("rb"),
        as_attachment=True,
        filename=uploaded_file.name.rsplit("/", 1)[-1],
    )


@login_required
@admin_required
@require_POST
def set_landlord_status(request, pk, status):
    landlord = get_object_or_404(User, pk=pk, role=User.Role.LANDLORD)
    try:
        _landlord_status_update(landlord, request.user, status, request.POST.get("note", ""))
    except ValueError as error:
        messages.error(request, str(error))
        return redirect("administration:landlord_application_detail", pk=pk)
    messages.success(request, f"{landlord.get_full_name() or landlord.username} status updated.")
    if request.POST.get("return_to") == "dashboard":
        return redirect("administration:dashboard")
    return redirect("administration:review_landlords")


@login_required
@admin_required
@require_POST
def delete_landlord(request, pk):
    landlord = get_object_or_404(User, pk=pk, role=User.Role.LANDLORD)
    if landlord.pk == request.user.pk:
        raise PermissionDenied("Administrators cannot delete their own account.")

    files_to_delete = []
    application = LandlordApplication.objects.filter(applicant=landlord).first()
    if application:
        for field_name in ("identity_document", "ownership_document"):
            document = getattr(application, field_name)
            if document:
                files_to_delete.append((document.storage, document.name))
    if landlord.profile_photo:
        files_to_delete.append((landlord.profile_photo.storage, landlord.profile_photo.name))
    for image in HostelImage.objects.filter(hostel__landlord=landlord):
        files_to_delete.append((image.image.storage, image.image.name))

    try:
        with transaction.atomic():
            locked_landlord = User.objects.select_for_update().get(pk=landlord.pk)
            LandlordRemovalEvent.objects.create(
                administrator=request.user,
                landlord_user_id=locked_landlord.pk,
            )
            locked_landlord.delete()
    except ProtectedError:
        messages.error(
            request,
            "This landlord has protected booking, payment, withdrawal or message records. "
            "Suspend access instead to preserve that history.",
        )
        return redirect("administration:landlord_application_detail", pk=pk)

    for storage, filename in files_to_delete:
        storage.delete(filename)
    messages.success(request, "The landlord account and unprotected linked data were permanently deleted.")
    return redirect("administration:review_landlords")


@login_required
@admin_required
def review_hostels(request):
    queryset = Hostel.objects.select_related("landlord")
    status = request.GET.get("status", "")
    valid_statuses = {choice[0] for choice in Hostel.Verification.choices}
    if status in valid_statuses:
        queryset = queryset.filter(verification_status=status)
    else:
        status = ""
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(
            Q(name__icontains=query)
            | Q(town__icontains=query)
            | Q(county__icontains=query)
            | Q(landlord__username__icontains=query)
        )
    return render(request, "administration/hostels.html", {
        "page_obj": _page(queryset, request),
        "query": query,
        "status": status,
        "statuses": Hostel.Verification.choices,
    })


@login_required
@admin_required
def hostel_detail(request, pk):
    hostel = get_object_or_404(
        Hostel.objects.select_related("landlord").prefetch_related(
            "images", "amenities", "nearby_universities", "rooms__amenities",
            "review_history__actor",
        ),
        pk=pk,
    )
    form = HostelReviewForm()
    if request.method == "POST":
        form = HostelReviewForm(request.POST)
        if form.is_valid():
            action = form.cleaned_data["action"]
            try:
                _hostel_status_update(hostel, request.user, action, form.cleaned_data["note"])
            except ValueError as error:
                form.add_error(None, str(error))
            else:
                messages.success(request, "Hostel review saved.")
                return redirect("administration:hostel_detail", pk=pk)
    return render(request, "administration/hostel_detail.html", {
        "hostel": hostel,
        "form": form,
    })


@login_required
@admin_required
@require_POST
def approve_hostel(request, pk, action):
    hostel = get_object_or_404(Hostel.objects.select_related("landlord"), pk=pk)
    note = request.POST.get("note", "")
    try:
        _hostel_status_update(hostel, request.user, action, note)
    except ValueError as error:
        messages.error(request, str(error))
        return redirect("administration:hostel_detail", pk=pk)
    messages.success(request, f"Hostel listing {action.replace('_', ' ')} complete.")
    if request.POST.get("return_to") == "dashboard":
        return redirect("administration:dashboard")
    return redirect("administration:review_hostels")


@login_required
@admin_required
def bookings(request):
    queryset = Booking.objects.select_related("student", "hostel", "room")
    status = request.GET.get("status", "")
    valid_statuses = {choice[0] for choice in Booking.Status.choices}
    if status in valid_statuses:
        queryset = queryset.filter(status=status)
    else:
        status = ""
    query = request.GET.get("q", "").strip()
    if query:
        queryset = queryset.filter(
            Q(reference__icontains=query)
            | Q(student__username__icontains=query)
            | Q(hostel__name__icontains=query)
            | Q(hostel__landlord__username__icontains=query)
        )
    return render(request, "administration/bookings.html", {
        "page_obj": _page(queryset.order_by("-created_at"), request),
        "status": status,
        "statuses": Booking.Status.choices,
        "query": query,
    })


@login_required
@admin_required
def financials(request):
    category = request.GET.get("view", "payments")
    if category == "withdrawals":
        items = Withdrawal.objects.select_related("landlord").order_by("-created_at")
    elif category == "balances":
        earned = Payment.objects.filter(
            landlord_id=OuterRef("pk"),
            status=Payment.Status.SUCCESS,
        ).values("landlord_id").annotate(total=Sum("landlord_entitlement")).values("total")
        withdrawn = Withdrawal.objects.filter(
            landlord_id=OuterRef("pk"),
            status__in=[Withdrawal.Status.APPROVED, Withdrawal.Status.PROCESSED],
        ).values("landlord_id").annotate(total=Sum("amount")).values("total")
        successful_count = Payment.objects.filter(
            landlord_id=OuterRef("pk"),
            status=Payment.Status.SUCCESS,
        ).values("landlord_id").annotate(total=Count("pk")).values("total")
        money_field = DecimalField(max_digits=14, decimal_places=2)
        items = User.objects.filter(
            role=User.Role.LANDLORD,
            landlord_status=User.LandlordStatus.APPROVED,
        ).annotate(
            total_earned=Coalesce(Subquery(earned, output_field=money_field), Value(Decimal("0.00")), output_field=money_field),
            withdrawn_amount=Coalesce(Subquery(withdrawn, output_field=money_field), Value(Decimal("0.00")), output_field=money_field),
            successful_payment_count=Coalesce(Subquery(successful_count), Value(0)),
        ).annotate(
            available_balance=F("total_earned") - F("withdrawn_amount"),
        ).order_by("username")
    else:
        category = "commissions" if category == "commissions" else "payments"
        items = Payment.objects.filter(status=Payment.Status.SUCCESS).select_related(
            "student", "landlord", "booking", "hostel",
        ).order_by("-paid_at", "-created_at")
    return render(request, "administration/financials.html", {
        "category": category,
        "page_obj": _page(items, request),
    })


@login_required
@admin_required
@require_POST
def withdrawal_action(request, pk, action):
    withdrawal = get_object_or_404(Withdrawal, pk=pk)
    if action not in {"approve", "reject"} or withdrawal.status != Withdrawal.Status.PENDING:
        messages.error(request, "This withdrawal cannot be actioned.")
        return redirect("/administration/financials/?view=withdrawals")
    withdrawal.status = (
        Withdrawal.Status.APPROVED if action == "approve" else Withdrawal.Status.REJECTED
    )
    withdrawal.save(update_fields=["status"])
    notify_user(
        withdrawal.landlord,
        f"Withdrawal {action}d",
        f"Your KSh {withdrawal.amount} withdrawal request was {action}d.",
        "/accounts/dashboard/",
    )
    messages.success(request, f"Withdrawal request {action}d.")
    return redirect("/administration/financials/?view=withdrawals")


@login_required
@admin_required
def disputes(request):
    queryset = BookingDispute.objects.select_related(
        "booking__student", "booking__hostel", "raised_by", "resolved_by",
    )
    return render(request, "administration/disputes.html", {
        "page_obj": _page(queryset, request),
    })


@login_required
@admin_required
@require_POST
def resolve_dispute(request, pk):
    dispute = get_object_or_404(BookingDispute.objects.select_related("booking"), pk=pk)
    form = DisputeReviewForm(request.POST, instance=dispute)
    if form.is_valid():
        dispute = form.save(commit=False)
        if dispute.status == BookingDispute.Status.RESOLVED:
            dispute.resolved_by = request.user
            dispute.resolved_at = timezone.now()
        dispute.save()
        notify_user(
            dispute.raised_by,
            "Booking dispute updated",
            f"Your dispute for booking {dispute.booking.reference} is now {dispute.get_status_display().lower()}.",
            "/accounts/dashboard/",
        )
        messages.success(request, "Dispute updated.")
    else:
        messages.error(request, "Please provide valid dispute information.")
    return redirect("administration:disputes")


@login_required
@admin_required
def reports(request):
    return render(request, "administration/reports.html", {
        "page_obj": _page(
            PropertyReport.objects.select_related("hostel", "reporter", "reviewed_by"),
            request,
        ),
    })


@login_required
@admin_required
@require_POST
def review_report(request, pk):
    report = get_object_or_404(PropertyReport.objects.select_related("reporter"), pk=pk)
    form = PropertyReportReviewForm(request.POST, instance=report)
    if form.is_valid():
        report = form.save(commit=False)
        report.reviewed_by = request.user
        report.save()
        notify_user(
            report.reporter,
            "Property report updated",
            f"Your report about {report.hostel.name} was marked {report.get_status_display().lower()}.",
            "/accounts/dashboard/",
        )
        messages.success(request, "Report updated.")
    else:
        messages.error(request, "Please provide valid report information.")
    return redirect("administration:reports")
