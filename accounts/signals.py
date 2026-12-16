from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import (
    LandlordApplication,
    LandlordApplicationEvent,
    User,
    notify_administrators,
    notify_user,
)


@receiver(post_save, sender=User)
def create_landlord_application(sender, instance, created, **kwargs):
    if instance.role != User.Role.LANDLORD:
        return
    application, application_created = LandlordApplication.objects.get_or_create(
        applicant=instance,
    )
    if not application_created:
        return
    LandlordApplicationEvent.objects.create(
        application=application,
        actor=instance,
        previous_status="",
        status=instance.landlord_status,
        note="Application submitted.",
    )
    notify_user(
        instance,
        "Landlord application submitted",
        "Your application is pending administrator review.",
        "/accounts/dashboard/",
    )
    notify_administrators(
        "New landlord application",
        f"{instance.get_full_name() or instance.username} submitted a landlord application.",
        "/administration/landlords/?status=pending",
    )
