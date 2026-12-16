from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from .models import Hostel, HostelImage, Room
from accounts.models import User, notify_administrators, notify_user
from .forms import HostelForm, PropertyReportForm, RoomForm


def home(request):
    hostels = Hostel.objects.filter(
        verification_status=Hostel.Verification.APPROVED,
        is_published=True,
        landlord__landlord_status=User.LandlordStatus.APPROVED,
    ).select_related("landlord").prefetch_related("rooms", "images")[:8]
    return render(request, "home.html", {"hostels": hostels})


def hostel_list(request):
    hostels = Hostel.objects.filter(
        verification_status=Hostel.Verification.APPROVED,
        is_published=True,
        landlord__landlord_status=User.LandlordStatus.APPROVED,
    ).annotate(lowest=Min("rooms__price")).prefetch_related("rooms", "amenities")

    university = request.GET.get("university")
    county = request.GET.get("county")
    town = request.GET.get("town")
    room_type = request.GET.get("room_type")
    min_price = request.GET.get("min_price")
    max_price = request.GET.get("max_price")
    verified = request.GET.get("verified")

    if university:
        hostels = hostels.filter(nearby_universities__name__icontains=university)
    if county:
        hostels = hostels.filter(county__icontains=county)
    if town:
        hostels = hostels.filter(town__icontains=town)
    if room_type:
        hostels = hostels.filter(rooms__room_type__iexact=room_type)
    if min_price:
        hostels = hostels.filter(rooms__price__gte=min_price)
    if max_price:
        hostels = hostels.filter(rooms__price__lte=max_price)
    if verified:
        hostels = hostels.filter(verification_status=Hostel.Verification.APPROVED)

    sort = request.GET.get("sort")
    if sort == "price_low":
        hostels = hostels.order_by("lowest")
    elif sort == "price_high":
        hostels = hostels.order_by("-lowest")
    elif sort == "newest":
        hostels = hostels.order_by("-created_at")
    return render(request, "properties/list.html", {"hostels": hostels.distinct()})


@login_required
def hostel_detail(request, pk):
    hostel = get_object_or_404(
        Hostel.objects.prefetch_related("rooms", "images", "amenities"),
        pk=pk,
        verification_status=Hostel.Verification.APPROVED,
        is_published=True,
        landlord__landlord_status=User.LandlordStatus.APPROVED,
    )
    form = PropertyReportForm()
    if request.method == "POST":
        if not request.user.is_authenticated or not request.user.is_student():
            messages.error(request, "Please sign in as a student to report a listing.")
            return redirect("accounts:login")
        form = PropertyReportForm(request.POST)
        if form.is_valid():
            report = form.save(commit=False)
            report.hostel = hostel
            report.reporter = request.user
            report.save()
            notify_administrators(
                "New property report",
                f"A student reported {hostel.name}.",
                "/administration/reports/",
            )
            messages.success(request, "Your report was sent to the administrators.")
            return redirect("property_detail", pk=pk)
    return render(request, "properties/detail.html", {"hostel": hostel, "report_form": form})


@login_required
def manage_hostels(request):
    if (
        not request.user.is_landlord()
        or request.user.landlord_status != request.user.LandlordStatus.APPROVED
    ):
        messages.error(request, "Landlord access requires administrator approval.")
        return redirect("accounts:dashboard")
    hostels = Hostel.objects.filter(landlord=request.user)
    return render(request, "properties/manage.html", {"hostels": hostels})


@login_required
def create_hostel(request):
    if (
        not request.user.is_landlord()
        or request.user.landlord_status != request.user.LandlordStatus.APPROVED
    ):
        messages.error(request, "Landlord access requires administrator approval.")
        return redirect("accounts:dashboard")
    if request.method == "POST":
        form = HostelForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                hostel = form.save(commit=False)
                hostel.landlord = request.user
                hostel.save()
                form.save_m2m()
                for image in form.cleaned_data["images"]:
                    HostelImage.objects.create(hostel=hostel, image=image)
            notify_administrators(
                "New hostel listing",
                f"{request.user.get_full_name() or request.user.username} submitted {hostel.name} for review.",
                "/administration/hostels/?status=pending",
            )
            notify_user(
                request.user,
                "Hostel listing submitted",
                f"{hostel.name} is pending administrator approval.",
                "/properties/manage/hostels/",
            )
            messages.success(request, "Hostel submitted for administrator approval.")
            return redirect("manage_hostels")
    else:
        form = HostelForm()
    return render(request, "properties/form.html", {"form": form, "title": "Add Hostel"})


@login_required
def create_room(request, hostel_id):
    if (
        not request.user.is_landlord()
        or request.user.landlord_status != request.user.LandlordStatus.APPROVED
    ):
        messages.error(request, "Landlord access requires administrator approval.")
        return redirect("accounts:dashboard")
    hostel = get_object_or_404(Hostel, pk=hostel_id, landlord=request.user)
    if request.method == "POST":
        form = RoomForm(request.POST)
        if form.is_valid():
            room = form.save(commit=False)
            room.hostel = hostel
            room.save()
            form.save_m2m()
            messages.success(request, "Room added.")
            return redirect("manage_hostels")
    else:
        form = RoomForm()
    return render(request, "properties/form.html", {"form": form, "title": f"Add Room to {hostel.name}"})


@login_required
def update_hostel(request, hostel_id):
    if (
        not request.user.is_landlord()
        or request.user.landlord_status != request.user.LandlordStatus.APPROVED
    ):
        messages.error(request, "Landlord access requires administrator approval.")
        return redirect("accounts:dashboard")
    hostel = get_object_or_404(Hostel, pk=hostel_id, landlord=request.user)
    if request.method == "POST":
        form = HostelForm(request.POST, request.FILES, instance=hostel)
        if form.is_valid():
            with transaction.atomic():
                hostel = form.save(commit=False)
                hostel.verification_status = Hostel.Verification.PENDING
                hostel.is_published = False
                hostel.review_note = ""
                hostel.save()
                form.save_m2m()
                for image in form.cleaned_data["images"] or []:
                    HostelImage.objects.create(hostel=hostel, image=image)
            notify_administrators(
                "Hostel listing resubmitted",
                f"{hostel.name} was updated and needs review.",
                "/administration/hostels/?status=pending",
            )
            messages.success(request, "Changes saved. The hostel is pending review again.")
            return redirect("manage_hostels")
    else:
        form = HostelForm(instance=hostel)
    return render(request, "properties/form.html", {"form": form, "title": f"Update {hostel.name}"})
