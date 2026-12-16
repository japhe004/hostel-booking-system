from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.db import models
from django.db.models import Q
from .private_storage import PrivateFileStorage

private_file_storage = PrivateFileStorage()


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        LANDLORD = "landlord", "Landlord"
        ADMIN = "admin", "Administrator"

    class LandlordStatus(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        INFORMATION_REQUESTED = "information_requested", "Information requested"
        SUSPENDED = "suspended", "Suspended"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    landlord_status = models.CharField(
        max_length=30,
        choices=LandlordStatus.choices,
        default=LandlordStatus.PENDING,
    )
    phone = models.CharField(max_length=20, blank=True)
    profile_photo = models.ImageField(upload_to="profiles/", blank=True)
    institution = models.ForeignKey(
        "institutions.University", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="students",
    )
    is_suspended = models.BooleanField(default=False)

    def is_student(self):
        return self.role == self.Role.STUDENT

    def is_landlord(self):
        return self.role == self.Role.LANDLORD

    def is_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

    def get_messaging_role_display(self):
        if self.is_admin():
            return self.Role.ADMIN.label
        return self.get_role_display()


class LandlordApplication(models.Model):
    applicant = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="landlord_application",
    )
    national_id = models.CharField(max_length=30, blank=True)
    hostel_name = models.CharField(max_length=150, blank=True)
    county = models.CharField(max_length=100, blank=True)
    location = models.CharField(max_length=200, blank=True)
    ownership_information = models.TextField(blank=True)
    identity_document = models.FileField(
        upload_to="landlord-verification/identity/",
        storage=private_file_storage,
        blank=True,
    )
    ownership_document = models.FileField(
        upload_to="landlord-verification/ownership/",
        storage=private_file_storage,
        blank=True,
    )
    rejection_reason = models.TextField(blank=True)
    information_request = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="landlord_applications_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"Landlord application: {self.applicant.username}"


class LandlordApplicationEvent(models.Model):
    application = models.ForeignKey(
        LandlordApplication,
        on_delete=models.CASCADE,
        related_name="history",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="landlord_application_events",
    )
    previous_status = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=30, choices=User.LandlordStatus.choices)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class LandlordRemovalEvent(models.Model):
    administrator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="landlord_removal_events",
    )
    landlord_user_id = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class UserNotificationQuerySet(models.QuerySet):
    def unread(self):
        return self.filter(read_at__isnull=True)


class UserNotification(models.Model):
    objects = UserNotificationQuerySet.as_manager()

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    url = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} — {self.recipient.username}"


def notify_user(recipient, title, message, url=""):
    return UserNotification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        url=url,
    )


def administrator_users():
    return User.objects.filter(Q(role=User.Role.ADMIN) | Q(is_superuser=True)).distinct()


def notify_administrators(title, message, url=""):
    return [
        notify_user(user, title, message, url)
        for user in administrator_users()
    ]
