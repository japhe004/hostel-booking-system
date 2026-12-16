from django.db import models
from django.conf import settings
from institutions.models import University


class Amenity(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Hostel(models.Model):
    class Verification(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        INFORMATION_REQUESTED = "information_requested", "Corrections requested"
        SUSPENDED = "suspended", "Suspended"

    landlord = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hostels",
    )
    name = models.CharField(max_length=200)
    description = models.TextField()
    county = models.CharField(max_length=100)
    town = models.CharField(max_length=100)
    physical_location = models.CharField(max_length=255)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    nearby_universities = models.ManyToManyField(University, blank=True)
    phone = models.CharField(max_length=20)
    amenities = models.ManyToManyField(Amenity, blank=True)
    house_rules = models.TextField(blank=True)
    bedsitter_count = models.PositiveIntegerField(default=0, verbose_name="Bedsitter quantity")
    single_room_count = models.PositiveIntegerField(default=0, verbose_name="Single room quantity")
    one_bedroom_count = models.PositiveIntegerField(default=0, verbose_name="One-bedroom quantity")
    two_bedroom_count = models.PositiveIntegerField(default=0, verbose_name="Two-bedroom quantity")
    review_note = models.TextField(blank=True)
    verification_status = models.CharField(
        max_length=30, choices=Verification.choices, default=Verification.PENDING,
    )
    is_published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @property
    def lowest_price(self):
        price = self.rooms.aggregate(models.Min("price"))["price__min"]
        return price

    @property
    def available_beds_count(self):
        return sum(room.available_beds for room in self.rooms.all())


class HostelImage(models.Model):
    hostel = models.ForeignKey(Hostel, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="hostels/")
    caption = models.CharField(max_length=200, blank=True)


class Room(models.Model):
    hostel = models.ForeignKey(Hostel, on_delete=models.CASCADE, related_name="rooms")
    room_number = models.CharField(max_length=50)
    room_type = models.CharField(max_length=50)
    bed_count = models.PositiveIntegerField(default=1)
    available_beds = models.PositiveIntegerField(default=1)
    occupied_beds = models.PositiveIntegerField(default=0)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    amenities = models.ManyToManyField(Amenity, blank=True)
    is_available = models.BooleanField(default=True)

    class Meta:
        unique_together = ("hostel", "room_number")

    def __str__(self):
        return f"{self.hostel.name} - {self.room_number}"


class HostelReviewEvent(models.Model):
    hostel = models.ForeignKey(Hostel, on_delete=models.CASCADE, related_name="review_history")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hostel_review_events",
    )
    previous_status = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=30, choices=Hostel.Verification.choices)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class PropertyReport(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWED = "reviewed", "Reviewed"
        RESOLVED = "resolved", "Resolved"

    hostel = models.ForeignKey(Hostel, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="property_reports",
    )
    reason = models.CharField(max_length=100)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    admin_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="property_reports_reviewed",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
