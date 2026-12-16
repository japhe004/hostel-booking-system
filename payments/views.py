import os
import requests
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.db import transaction
from django.contrib import messages
from bookings.models import Booking
from .models import Payment, PlatformConfig
from accounts.models import notify_user


@login_required
def initiate(request, booking_id):
    booking = get_object_or_404(
        Booking.objects.select_related("hostel", "room"),
        pk=booking_id, student=request.user,
    )
    if request.method == "POST":
        phone = request.POST.get("phone", "").strip()
        if not phone:
            messages.error(request, "Enter an M-Pesa phone number.")
            return render(request, "payments/initiate.html", {"booking": booking})

        config = PlatformConfig.objects.first()
        commission_rate = config.commission_percent if config else 10
        commission = round(booking.amount * commission_rate / 100, 2)
        entitlement = booking.amount - commission

        payment, _ = Payment.objects.get_or_create(
            booking=booking,
            defaults={
                "student": request.user,
                "landlord": booking.hostel.landlord,
                "hostel": booking.hostel,
                "amount": booking.amount,
                "commission": commission,
                "landlord_entitlement": entitlement,
                "phone": phone,
            },
        )
        booking.status = Booking.Status.PROCESSING
        booking.save(update_fields=["status"])

        if os.getenv("DARAJA_CONSUMER_KEY"):
            try:
                auth = requests.get(
                    "https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials",
                    auth=(os.getenv("DARAJA_CONSUMER_KEY"), os.getenv("DARAJA_CONSUMER_SECRET")),
                    timeout=10,
                )
                auth.raise_for_status()
                token = auth.json()["access_token"]
                timestamp = timezone.now().strftime("%Y%m%d%H%M%S")
                import base64
                password = base64.b64encode(
                    f"{os.getenv('DARAJA_SHORTCODE')}{os.getenv('DARAJA_PASSKEY')}{timestamp}".encode()
                ).decode()
                response = requests.post(
                    "https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest",
                    json={
                        "BusinessShortCode": os.getenv("DARAJA_SHORTCODE"),
                        "Password": password,
                        "Timestamp": timestamp,
                        "TransactionType": "CustomerPayBillOnline",
                        "Amount": str(int(booking.amount)),
                        "PartyA": phone,
                        "PartyB": os.getenv("DARAJA_SHORTCODE"),
                        "PhoneNumber": phone,
                        "CallBackURL": os.getenv("DARAJA_CALLBACK_URL"),
                        "AccountReference": booking.reference,
                        "TransactionDesc": "Hostel booking",
                    },
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=15,
                )
                response.raise_for_status()
                daraja = response.json()
                payment.merchant_request_id = daraja.get("MerchantRequestID", "")
                payment.checkout_request_id = daraja.get("CheckoutRequestID", "")
                payment.save(update_fields=["merchant_request_id", "checkout_request_id"])
            except requests.RequestException:
                payment.status = Payment.Status.FAILED
                payment.save(update_fields=["status"])
                booking.status = Booking.Status.FAILED
                booking.save(update_fields=["status"])
                room = booking.room.__class__.objects.select_for_update().get(pk=booking.room_id)
                room.available_beds += 1
                room.occupied_beds = max(0, room.occupied_beds - 1)
                room.save(update_fields=["available_beds", "occupied_beds"])
                messages.error(request, "M-Pesa could not be reached. Please try again.")
                return render(request, "payments/initiate.html", {"booking": booking})

            messages.success(request, "Payment request submitted. Complete it on your phone.")
        else:
            # Keep the booking and payment pending, and be explicit that no
            # external payment request has been sent in an unconfigured setup.
            payment.status = Payment.Status.PENDING
            payment.save(update_fields=["status"])
            messages.warning(
                request,
                "M-Pesa is not configured yet. No payment was requested; this booking remains pending.",
            )
        return redirect("accounts:dashboard")
    return render(request, "payments/initiate.html", {"booking": booking})


@csrf_exempt
def mpesa_callback(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        import json
        data = json.loads(request.body or "{}")
        callback = data.get("Body", {}).get("stkCallback", {})
        checkout_id = callback.get("CheckoutRequestID")
        if not checkout_id:
            return JsonResponse({"ok": False})
        with transaction.atomic():
            payment = Payment.objects.select_for_update().filter(
                checkout_request_id=checkout_id,
            ).select_related("booking").first()
            if not payment:
                return JsonResponse({"ok": True})
            if payment.status in {Payment.Status.SUCCESS, Payment.Status.FAILED}:
                return JsonResponse({"ok": True})
            if callback.get("ResultCode") == 0:
                metadata = callback.get("CallbackMetadata", {}).get("Item", [])
                values = {item.get("Name"): item.get("Value") for item in metadata}
                payment.status = Payment.Status.SUCCESS
                payment.mpesa_receipt = values.get("MpesaReceiptNumber", "")
                payment.paid_at = timezone.now()
                payment.callback_data = data
                payment.save()
                payment.booking.status = Booking.Status.CONFIRMED
                payment.booking.save(update_fields=["status"])
                notify_user(
                    payment.student,
                    "Booking payment received",
                    f"Payment for booking {payment.booking.reference} was confirmed.",
                    "/accounts/dashboard/",
                )
                notify_user(
                    payment.landlord,
                    "New paid booking",
                    f"Booking {payment.booking.reference} at {payment.hostel.name} has been paid.",
                    "/accounts/dashboard/",
                )
            else:
                payment.status = Payment.Status.FAILED
                payment.callback_data = data
                payment.save(update_fields=["status", "callback_data"])
                payment.booking.status = Booking.Status.FAILED
                payment.booking.save(update_fields=["status"])
                # Release the reserved capacity exactly once. The callback is
                # idempotent because terminal payment states return above.
                room = payment.booking.room.__class__.objects.select_for_update().get(
                    pk=payment.booking.room_id,
                )
                room.available_beds += 1
                room.occupied_beds = max(0, room.occupied_beds - 1)
                room.save(update_fields=["available_beds", "occupied_beds"])
                notify_user(
                    payment.student,
                    "M-Pesa payment failed",
                    f"Payment for booking {payment.booking.reference} was not completed. The bed is available again.",
                    "/accounts/dashboard/",
                )
        return JsonResponse({"ok": True})
    except Exception:
        return JsonResponse({"ok": False}, status=400)

# Create your views here.
