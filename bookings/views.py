import uuid
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from properties.models import Room
from .models import Booking


@login_required
def create_booking(request, room_id):
    if not request.user.is_student():
        messages.error(request, "Only student accounts can make bookings.")
        return redirect("accounts:dashboard")

    room = get_object_or_404(Room.objects.select_related("hostel"), pk=room_id)
    if not room.hostel.is_published or room.available_beds < 1:
        messages.error(request, "This room is unavailable.")
        return redirect("property_detail", pk=room.hostel_id)

    if request.method == "POST":
        check_in = request.POST.get("check_in_date")
        if not check_in:
            messages.error(request, "Please select a check-in date.")
        else:
            with transaction.atomic():
                locked_room = Room.objects.select_for_update().get(pk=room.pk)
                if locked_room.available_beds < 1:
                    messages.error(request, "That bed was just reserved.")
                    return redirect("property_detail", pk=room.hostel_id)
                locked_room.available_beds -= 1
                locked_room.occupied_beds += 1
                locked_room.save(update_fields=["available_beds", "occupied_beds"])
                booking = Booking.objects.create(
                    reference=f"HB-{uuid.uuid4().hex[:10].upper()}",
                    student=request.user,
                    hostel=locked_room.hostel,
                    room=locked_room,
                    check_in_date=check_in,
                    amount=locked_room.price,
                )
            return redirect("payments:initiate", booking_id=booking.pk)
    return render(request, "bookings/create.html", {"room": room})

# Create your views here.
