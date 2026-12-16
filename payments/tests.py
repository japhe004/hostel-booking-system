import json
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import User, UserNotification
from bookings.models import Booking
from properties.models import Hostel, Room
from .models import Payment


class MpesaCallbackTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username="student", password="test-password", role=User.Role.STUDENT,
        )
        self.landlord = User.objects.create_user(
            username="landlord", password="test-password", role=User.Role.LANDLORD,
            landlord_status=User.LandlordStatus.APPROVED,
        )
        self.hostel = Hostel.objects.create(
            landlord=self.landlord,
            name="Test Hostel",
            description="A test property",
            county="Nairobi",
            town="Nairobi",
            physical_location="CBD",
            phone="0712345678",
            verification_status=Hostel.Verification.APPROVED,
            is_published=True,
        )
        self.room = Room.objects.create(
            hostel=self.hostel,
            room_number="A1",
            room_type="Single",
            bed_count=1,
            available_beds=0,
            occupied_beds=1,
            price=Decimal("10000.00"),
        )
        self.booking = Booking.objects.create(
            reference="HB-TEST000001",
            student=self.student,
            hostel=self.hostel,
            room=self.room,
            check_in_date="2026-12-10",
            amount=Decimal("10000.00"),
            status=Booking.Status.PROCESSING,
        )
        self.payment = Payment.objects.create(
            student=self.student,
            landlord=self.landlord,
            hostel=self.hostel,
            booking=self.booking,
            amount=self.booking.amount,
            commission=Decimal("1000.00"),
            landlord_entitlement=Decimal("9000.00"),
            phone="0712345678",
            checkout_request_id="ws_CO_test_123",
            status=Payment.Status.PROCESSING,
        )

    def _post_callback(self, result_code, metadata=None):
        payload = {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": self.payment.checkout_request_id,
                    "ResultCode": result_code,
                    "CallbackMetadata": {"Item": metadata or []},
                },
            },
        }
        return self.client.post(
            reverse("payments:mpesa_callback"),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_successful_callback_confirms_booking_and_notifies_both_parties(self):
        response = self._post_callback(0, [
            {"Name": "MpesaReceiptNumber", "Value": "RCP123"},
        ])

        self.assertEqual(response.status_code, 200)
        self.payment.refresh_from_db()
        self.booking.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.SUCCESS)
        self.assertEqual(self.payment.mpesa_receipt, "RCP123")
        self.assertEqual(self.booking.status, Booking.Status.CONFIRMED)
        self.assertTrue(UserNotification.objects.filter(
            recipient=self.student, title="Booking payment received",
        ).exists())
        self.assertTrue(UserNotification.objects.filter(
            recipient=self.landlord, title="New paid booking",
        ).exists())

    def test_failed_callback_releases_capacity_once(self):
        self._post_callback(1)
        self._post_callback(1)

        self.payment.refresh_from_db()
        self.booking.refresh_from_db()
        self.room.refresh_from_db()
        self.assertEqual(self.payment.status, Payment.Status.FAILED)
        self.assertEqual(self.booking.status, Booking.Status.FAILED)
        self.assertEqual(self.room.available_beds, 1)
        self.assertEqual(self.room.occupied_beds, 0)
