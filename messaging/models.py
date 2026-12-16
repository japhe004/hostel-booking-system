from django.db import models
from django.conf import settings
from institutions.models import University


class Conversation(models.Model):
    class Type(models.TextChoices):
        PRIVATE = "private", "Private"
        GROUP = "group", "Group"

    conversation_type = models.CharField(max_length=20, choices=Type.choices)
    name = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    group_picture = models.ImageField(upload_to="messaging/groups/", blank=True)
    institution = models.ForeignKey(
        University, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="message_conversations",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_conversations",
    )
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="conversations",
        through="ConversationMember",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("institution",),
                condition=models.Q(conversation_type="group", institution__isnull=False),
                name="unique_institution_group_conversation",
            ),
        ]


class ConversationMember(models.Model):
    class Role(models.TextChoices):
        MEMBER = "member", "Member"
        ADMIN = "admin", "Group administrator"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="members",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversation_memberships",
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.MEMBER)
    is_active = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    last_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("conversation", "user"), name="unique_conversation_member",
            ),
        ]
        ordering = ["joined_at", "pk"]


class GroupMembershipEvent(models.Model):
    class Action(models.TextChoices):
        CREATED = "created", "Created group"
        INVITED = "invited", "Added participant"
        REMOVED = "removed", "Removed participant"
        LEFT = "left", "Left group"

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="membership_events",
    )
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="group_membership_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
        related_name="group_membership_actions",
    )
    action = models.CharField(max_length=16, choices=Action.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages",
    )
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    content = models.TextField()
    reply_to = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    client_message_id = models.UUIDField(null=True, blank=True, unique=True)

    class Meta:
        ordering = ["created_at", "pk"]


class MessageReceipt(models.Model):
    message = models.ForeignKey(
        Message, on_delete=models.CASCADE, related_name="receipts",
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="message_receipts",
    )
    delivered_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("message", "recipient"), name="unique_message_recipient_receipt",
            ),
        ]
