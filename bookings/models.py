from django.db import models
from django.conf import settings
from properties.models import Hostel, Room


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending_payment", "Pending Payment"
        PROCESSING = "payment_processing", "Payment Processing"
        FAILED = "payment_failed", "Payment Failed"
        CONFIRMED = "confirmed", "Confirmed"
        AWAITING = "awaiting_checkin", "Awaiting Check-in"
        CHECKED_IN = "checked_in", "Checked In"
        COMPLETED = "completed", "Completed"
        CANCEL_REQUESTED = "cancellation_requested", "Cancellation Requested"
        CANCELLED = "cancelled", "Cancelled"
        REFUND_PENDING = "refund_pending", "Refund Pending"
        REFUNDED = "refunded", "Refunded"
        DISPUTED = "disputed", "Disputed"

    reference = models.CharField(max_length=30, unique=True)
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings",
    )
    hostel = models.ForeignKey(Hostel, on_delete=models.PROTECT)
    room = models.ForeignKey(Room, on_delete=models.PROTECT)
    check_in_date = models.DateField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.PENDING)
    student_confirmed_checkin = models.BooleanField(default=False)
    landlord_confirmed_checkin = models.BooleanField(default=False)
    cancellation_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.reference


class BookingDispute(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        UNDER_REVIEW = "under_review", "Under Review"
        RESOLVED = "resolved", "Resolved"

    booking = models.OneToOneField(
        Booking,
        on_delete=models.CASCADE,
        related_name="dispute",
    )
    raised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="booking_disputes",
    )
    details = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    resolution_note = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="disputes_resolved",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
