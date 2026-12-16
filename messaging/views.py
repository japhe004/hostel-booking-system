from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User, administrator_users, notify_user
from properties.models import Hostel
from institutions.models import University
from .forms import GroupConversationForm
from .models import (
    Conversation, ConversationMember, GroupMembershipEvent, Message, MessageReceipt,
)

MESSAGE_MAX_LENGTH = 4000


def messaging_enabled_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not settings.MESSAGING_ENABLED:
            return HttpResponse(
                "Messaging is currently disabled.",
                status=503,
                content_type="text/plain",
            )
        return view_func(request, *args, **kwargs)
    return wrapped


def _active_admins():
    return administrator_users().filter(is_active=True, is_suspended=False)


def _eligible_recipients(user, role, query=""):
    if not user.is_active or user.is_suspended:
        return User.objects.none()
    if role == User.Role.ADMIN:
        recipients = User.objects.filter(
            Q(is_superuser=True) | Q(role=User.Role.ADMIN, is_superuser=False),
        )
    else:
        recipients = User.objects.filter(role=role, is_superuser=False)
    recipients = recipients.filter(
        is_active=True,
        is_suspended=False,
    ).exclude(pk=user.pk)

    if query:
        recipients = recipients.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        )
    return recipients.order_by("first_name", "last_name", "username").distinct()


def _eligible_group_users(user, query=""):
    if not user.is_active or user.is_suspended:
        return User.objects.none()
    return User.objects.filter(
        is_active=True,
        is_suspended=False,
    ).filter(
        Q(role__in=(User.Role.STUDENT, User.Role.LANDLORD, User.Role.ADMIN))
        | Q(is_superuser=True)
    ).exclude(pk=user.pk).filter(
        Q(username__icontains=query)
        | Q(first_name__icontains=query)
        | Q(last_name__icontains=query)
    ).order_by("first_name", "last_name", "username")


def _get_or_create_private_conversation(participants, name="", created_by=None):
    participants = list({person.pk: person for person in participants}.values())
    if len(participants) != 2:
        raise ValueError("A private conversation must have exactly two participants.")
    participant_ids = {person.pk for person in participants}
    candidates = Conversation.objects.filter(
        conversation_type=Conversation.Type.PRIVATE,
        members__user__in=participant_ids,
        members__is_active=True,
    ).distinct()
    for conversation in candidates:
        active_ids = set(
            conversation.members.filter(is_active=True).values_list("user_id", flat=True)
        )
        if active_ids == participant_ids:
            return conversation
    conversation = Conversation.objects.create(
        conversation_type=Conversation.Type.PRIVATE,
        name=name,
        created_by=created_by,
    )
    ConversationMember.objects.bulk_create([
        ConversationMember(
            conversation=conversation,
            user=person,
            role=ConversationMember.Role.MEMBER,
        )
        for person in participants
    ])
    return conversation


def _unread_count_for(conversation, membership):
    return MessageReceipt.objects.filter(
        message__conversation=conversation,
        recipient=membership.user,
        read_at__isnull=True,
        message__deleted_at__isnull=True,
        message__created_at__gte=membership.joined_at,
    ).exclude(message__sender=membership.user).count()


@login_required
@messaging_enabled_required
def inbox(request):
    if not request.user.is_active or request.user.is_suspended:
        raise Http404
    query = request.GET.get("q", "").strip()
    conversations = Conversation.objects.filter(
        members__user=request.user,
        members__is_active=True,
    ).prefetch_related("members__user").distinct().order_by("-created_at")
    if query:
        conversations = conversations.filter(
            Q(name__icontains=query)
            | Q(members__user__username__icontains=query)
            | Q(members__user__first_name__icontains=query)
            | Q(members__user__last_name__icontains=query)
        ).distinct()

    conversation_rows = []
    individual_rows = []
    group_rows = []
    total_unread = 0
    for conversation in conversations:
        members = list(conversation.members.filter(is_active=True).select_related("user"))
        current_membership = next(member for member in members if member.user_id == request.user.pk)
        peer = next((member.user for member in members if member.user_id != request.user.pk), None)
        latest_message = conversation.messages.filter(deleted_at__isnull=True).order_by(
            "-created_at", "-pk",
        ).filter(created_at__gte=current_membership.joined_at).first()
        unread_count = _unread_count_for(conversation, current_membership)
        row = {
            "conversation": conversation,
            "members": members,
            "peer": peer,
            "latest_message": latest_message,
            "unread_count": unread_count,
        }
        total_unread += unread_count
        conversation_rows.append(row)
        if conversation.conversation_type == Conversation.Type.GROUP:
            group_rows.append(row)
        else:
            individual_rows.append(row)
    return render(request, "messaging/inbox.html", {
        "conversation_rows": conversation_rows,
        "individual_rows": individual_rows,
        "group_rows": group_rows,
        "query": query,
        "role": request.user.role,
        "unread_messages": total_unread,
    })


@login_required
@messaging_enabled_required
def new_private_conversation(request, role):
    roles = {
        "landlord": User.Role.LANDLORD,
        "student": User.Role.STUDENT,
        "admin": User.Role.ADMIN,
    }
    if role not in roles:
        raise Http404
    target_role = roles[role]
    if not (request.user.is_student() or request.user.is_landlord() or request.user.is_admin()):
        raise Http404

    query = request.GET.get("q", "").strip()
    recipients = _eligible_recipients(request.user, target_role, query)
    if request.method == "POST":
        try:
            recipient_id = int(request.POST.get("recipient_id", ""))
        except (TypeError, ValueError):
            recipient_id = None
        recipient = recipients.filter(pk=recipient_id).first() if recipient_id else None
        if recipient is None:
            messages.error(request, "Choose an eligible recipient to start a conversation.")
        else:
            conversation = _get_or_create_private_conversation(
                [request.user, recipient],
                name="",
                created_by=request.user,
            )
            return redirect("messaging:detail", pk=conversation.pk)
    return render(request, "messaging/new_private.html", {
        "recipients": recipients,
        "query": query,
        "role_name": role,
        "role_label": dict(User.Role.choices).get(target_role, "User"),
    })


@login_required
@messaging_enabled_required
@require_POST
def contact_landlord(request, hostel_id):
    if not request.user.is_student():
        messages.error(request, "Only student accounts can contact a landlord from a hostel listing.")
        return redirect("accounts:dashboard")
    hostel = get_object_or_404(
        Hostel.objects.select_related("landlord"),
        pk=hostel_id,
        verification_status=Hostel.Verification.APPROVED,
        is_published=True,
        landlord__landlord_status=User.LandlordStatus.APPROVED,
    )
    conversation = _get_or_create_private_conversation(
        [request.user, hostel.landlord],
        name=f"{hostel.name} inquiry",
        created_by=request.user,
    )
    return redirect("messaging:detail", pk=conversation.pk)


@login_required
@messaging_enabled_required
@require_POST
def contact_administrators(request):
    if not request.user.is_landlord() and not request.user.is_student():
        messages.error(request, "This option is for students and landlords.")
        return redirect("accounts:dashboard")
    admins = list(_active_admins())
    if len(admins) == 1:
        conversation = _get_or_create_private_conversation(
            [request.user, admins[0]], created_by=request.user,
        )
        return redirect("messaging:detail", pk=conversation.pk)
    if len(admins) < 1:
        messages.error(request, "No administrator accounts are available yet.")
        return redirect("messaging:inbox")
    conversation = Conversation.objects.create(
        conversation_type=Conversation.Type.GROUP,
        name=f"Platform support: {request.user.get_full_name() or request.user.username}",
        created_by=request.user,
    )
    participants = [request.user, *admins]
    ConversationMember.objects.bulk_create([
        ConversationMember(
            conversation=conversation,
            user=person,
            role=(ConversationMember.Role.ADMIN if person == request.user else ConversationMember.Role.MEMBER),
        )
        for person in participants
    ])
    for person in participants:
        GroupMembershipEvent.objects.create(
            conversation=conversation,
            member=person,
            actor=request.user,
            action=(
                GroupMembershipEvent.Action.CREATED
                if person == request.user else GroupMembershipEvent.Action.INVITED
            ),
        )
    return redirect("messaging:detail", pk=conversation.pk)


@login_required
@messaging_enabled_required
@require_POST
def contact_landlord_as_admin(request, landlord_id):
    if not request.user.is_admin():
        messages.error(request, "Only administrators can start landlord review conversations.")
        return redirect("accounts:dashboard")
    landlord = get_object_or_404(
        User,
        pk=landlord_id,
        role=User.Role.LANDLORD,
        is_active=True,
        is_suspended=False,
    )
    conversation = _get_or_create_private_conversation(
        [request.user, landlord],
        name=f"Landlord application: {landlord.get_full_name() or landlord.username}",
        created_by=request.user,
    )
    return redirect("messaging:detail", pk=conversation.pk)


@login_required
@messaging_enabled_required
def create_group(request):
    if not (request.user.is_student() or request.user.is_landlord() or request.user.is_admin()):
        raise Http404
    query = request.GET.get("q", "").strip()
    eligible_users = _eligible_group_users(request.user, query)
    form = GroupConversationForm(request.POST or None, request.FILES or None)
    form.fields["participants"].queryset = eligible_users
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            conversation = form.save(commit=False)
            conversation.conversation_type = Conversation.Type.GROUP
            conversation.created_by = request.user
            conversation.save()
            selected = list(form.cleaned_data["participants"])
            ConversationMember.objects.create(
                conversation=conversation,
                user=request.user,
                role=ConversationMember.Role.ADMIN,
            )
            ConversationMember.objects.bulk_create([
                ConversationMember(
                    conversation=conversation,
                    user=participant,
                    role=ConversationMember.Role.MEMBER,
                )
                for participant in selected
            ])
            for participant in [request.user, *selected]:
                GroupMembershipEvent.objects.create(
                    conversation=conversation,
                    member=participant,
                    actor=request.user,
                    action=GroupMembershipEvent.Action.CREATED if participant == request.user else GroupMembershipEvent.Action.INVITED,
                )
            for participant in selected:
                notify_user(
                    participant,
                    "Added to a group conversation",
                    "You were added to a group conversation.",
                    f"/messages/{conversation.pk}/",
                )
        messages.success(request, "Group conversation created.")
        return redirect("messaging:detail", pk=conversation.pk)
    return render(request, "messaging/group_form.html", {
        "form": form,
        "eligible_users": eligible_users,
        "query": query,
        "selected_participant_ids": request.POST.getlist("participants") if request.method == "POST" else [],
    })


@login_required
@messaging_enabled_required
def create_institution_group(request):
    if not request.user.is_admin():
        raise Http404
    institutions = University.objects.filter(is_active=True).order_by("name")
    if request.method == "POST":
        try:
            institution_id = int(request.POST.get("institution_id", ""))
        except (TypeError, ValueError):
            institution_id = None
        institution = institutions.filter(pk=institution_id).first() if institution_id else None
        if institution is None:
            messages.error(request, "Choose an active institution.")
        else:
            with transaction.atomic():
                conversation, _ = Conversation.objects.get_or_create(
                    conversation_type=Conversation.Type.GROUP,
                    institution=institution,
                    defaults={
                        "name": f"{institution.name} student group",
                        "description": f"Official group chat for students at {institution.name}.",
                        "created_by": request.user,
                    },
                )
                admin_membership, admin_membership_created = ConversationMember.objects.get_or_create(
                    conversation=conversation,
                    user=request.user,
                    defaults={"role": ConversationMember.Role.ADMIN},
                )
                admin_membership_reactivated = not admin_membership_created and not admin_membership.is_active
                if admin_membership_reactivated:
                    admin_membership.is_active = True
                    admin_membership.joined_at = timezone.now()
                    admin_membership.last_read_at = None
                    admin_membership.save(update_fields=["is_active", "joined_at", "last_read_at"])
                if admin_membership_created or admin_membership_reactivated:
                    GroupMembershipEvent.objects.create(
                        conversation=conversation,
                        member=request.user,
                        actor=request.user,
                        action=GroupMembershipEvent.Action.CREATED,
                    )
                students = User.objects.filter(
                    role=User.Role.STUDENT,
                    institution=institution,
                    is_active=True,
                    is_suspended=False,
                )
                for student in students:
                    membership, created = ConversationMember.objects.get_or_create(
                        conversation=conversation,
                        user=student,
                        defaults={"role": ConversationMember.Role.MEMBER},
                    )
                    reactivated = not created and not membership.is_active
                    if reactivated:
                        membership.is_active = True
                        membership.joined_at = timezone.now()
                        membership.last_read_at = None
                        membership.save(update_fields=["is_active", "joined_at", "last_read_at"])
                    if created or reactivated:
                        GroupMembershipEvent.objects.create(
                            conversation=conversation,
                            member=student,
                            actor=request.user,
                            action=GroupMembershipEvent.Action.INVITED,
                        )
                messages.success(request, f"Institution group for {institution.name} is ready.")
            return redirect("messaging:detail", pk=conversation.pk)
    return render(request, "messaging/institution_group_form.html", {
        "institutions": institutions,
    })


def _member_conversation_or_404(user, pk):
    if not user.is_active or user.is_suspended:
        raise Http404
    return get_object_or_404(
        Conversation.objects.filter(
            pk=pk,
            members__user=user,
            members__is_active=True,
        ).distinct(),
    )


@login_required
@messaging_enabled_required
@require_POST
def manage_group_members(request, pk, action):
    conversation = _member_conversation_or_404(request.user, pk)
    if conversation.conversation_type != Conversation.Type.GROUP:
        raise Http404
    actor_membership = get_object_or_404(
        ConversationMember,
        conversation=conversation,
        user=request.user,
        is_active=True,
    )
    if actor_membership.role != ConversationMember.Role.ADMIN and conversation.created_by_id != request.user.pk:
        messages.error(request, "Only group administrators can manage members.")
        return redirect("messaging:detail", pk=pk)

    if action == "add":
        active_member_ids = conversation.members.filter(is_active=True).values_list("user_id", flat=True)
        eligible = _eligible_group_users(request.user).exclude(pk__in=active_member_ids)
        try:
            selected_ids = {int(value) for value in request.POST.getlist("user_ids")}
        except (TypeError, ValueError):
            selected_ids = set()
        selected = list(eligible.filter(pk__in=selected_ids))
        if selected_ids and len(selected) == len(selected_ids):
            with transaction.atomic():
                for participant in selected:
                    membership, created = ConversationMember.objects.get_or_create(
                        conversation=conversation,
                        user=participant,
                        defaults={"role": ConversationMember.Role.MEMBER},
                    )
                    reactivated = not created and not membership.is_active
                    if reactivated:
                        membership.is_active = True
                        membership.joined_at = timezone.now()
                        membership.last_read_at = None
                        membership.save(update_fields=["is_active", "joined_at", "last_read_at"])
                    if created or reactivated:
                        GroupMembershipEvent.objects.create(
                            conversation=conversation,
                            member=participant,
                            actor=request.user,
                            action=GroupMembershipEvent.Action.INVITED,
                        )
                        notify_user(
                            participant,
                            "Added to a group conversation",
                            "You were added to a group conversation.",
                            f"/messages/{conversation.pk}/",
                        )
                messages.success(request, "Group members added.")
        else:
            messages.error(request, "Select only eligible participants.")
    elif action == "remove":
        try:
            member_id = int(request.POST.get("user_id", ""))
        except (TypeError, ValueError):
            member_id = None
        membership = ConversationMember.objects.filter(
            conversation=conversation,
            user_id=member_id,
            is_active=True,
        ).select_related("user").first()
        if membership is None:
            messages.error(request, "That user is not an active group member.")
        elif membership.user_id == request.user.pk:
            messages.error(request, "Use Leave group to remove yourself.")
        elif (
            membership.role == ConversationMember.Role.ADMIN
            and conversation.members.filter(is_active=True, role=ConversationMember.Role.ADMIN).count() <= 1
        ):
            messages.error(request, "Promote another group administrator before removing the last administrator.")
        else:
            membership.is_active = False
            membership.save(update_fields=["is_active"])
            GroupMembershipEvent.objects.create(
                conversation=conversation,
                member=membership.user,
                actor=request.user,
                action=GroupMembershipEvent.Action.REMOVED,
            )
            notify_user(
                membership.user,
                "Removed from a group conversation",
                "You were removed from a group conversation.",
                "/messages/",
            )
            messages.success(request, "Group member removed.")
    else:
        raise Http404
    return redirect("messaging:detail", pk=pk)


@login_required
@messaging_enabled_required
@require_POST
def leave_group(request, pk):
    conversation = _member_conversation_or_404(request.user, pk)
    if conversation.conversation_type != Conversation.Type.GROUP:
        raise Http404
    membership = get_object_or_404(
        ConversationMember, conversation=conversation, user=request.user, is_active=True,
    )
    if (
        membership.role == ConversationMember.Role.ADMIN
        and conversation.members.filter(is_active=True, role=ConversationMember.Role.ADMIN).count() <= 1
    ):
        messages.error(request, "Promote another group administrator before leaving this group.")
        return redirect("messaging:detail", pk=pk)
    membership.is_active = False
    membership.save(update_fields=["is_active"])
    GroupMembershipEvent.objects.create(
        conversation=conversation,
        member=request.user,
        actor=request.user,
        action=GroupMembershipEvent.Action.LEFT,
    )
    messages.success(request, "You left the group conversation.")
    return redirect("messaging:inbox")


def _clean_message_content(raw):
    """Validate and normalise message text. Raises ValidationError on bad input."""
    if not isinstance(raw, str):
        raise ValidationError("Message content is required.")
    text = raw.strip()
    if not text:
        raise ValidationError("Message content is required.")
    if len(text) > MESSAGE_MAX_LENGTH:
        raise ValidationError(f"Messages are limited to {MESSAGE_MAX_LENGTH} characters.")
    return text


def _create_message(conversation, sender, text, client_message_id=None):
    with transaction.atomic():
        message = Message.objects.create(
            conversation=conversation,
            sender=sender,
            content=text,
            client_message_id=client_message_id or None,
        )
        recipient_ids = ConversationMember.objects.filter(
            conversation=conversation,
            is_active=True,
        ).exclude(user=sender).values_list("user_id", flat=True)
        MessageReceipt.objects.bulk_create(
            [MessageReceipt(message=message, recipient_id=rid) for rid in recipient_ids],
            ignore_conflicts=True,
        )
    return message


@login_required
@messaging_enabled_required
@require_POST
def send_message(request, pk):
    """Plain-HTTP message send (works without WebSockets; used as WS fallback)."""
    conversation = _member_conversation_or_404(request.user, pk)
    try:
        text = _clean_message_content(request.POST.get("content", ""))
    except ValidationError as error:
        if request.headers.get("Accept", "").startswith("application/json") or request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"error": error.message}, status=400)
        messages.error(request, error.message)
        return redirect("messaging:detail", pk=pk)

    raw_client_id = (request.POST.get("client_message_id") or "").strip()
    client_message_id = None
    if raw_client_id:
        from uuid import UUID
        try:
            client_message_id = UUID(raw_client_id)
        except ValueError:
            client_message_id = None

    if client_message_id:
        existing = Message.objects.filter(
            conversation=conversation, sender=request.user, client_message_id=client_message_id,
        ).first()
        if existing:
            message = existing
        else:
            message = _create_message(conversation, request.user, text, client_message_id)
    else:
        message = _create_message(conversation, request.user, text)

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse(_message_payload(message), status=201)
    return redirect("messaging:detail", pk=pk)


def _message_payload(message):
    return {
        "id": message.pk,
        "content": message.content,
        "sender_id": message.sender_id,
        "sender_name": message.sender.get_full_name() or message.sender.username,
        "created_at": message.created_at.isoformat(),
        "client_message_id": str(message.client_message_id) if message.client_message_id else None,
    }


@login_required
@messaging_enabled_required
def conversation_messages(request, pk):
    """JSON polling endpoint: messages after `after` (a message id)."""
    conversation = _member_conversation_or_404(request.user, pk)
    membership = conversation.members.get(user=request.user, is_active=True)
    after = request.GET.get("after")
    qs = conversation.messages.filter(
        deleted_at__isnull=True,
        created_at__gte=membership.joined_at,
    ).select_related("sender")
    if after:
        try:
            anchor = Message.objects.get(pk=int(after), conversation=conversation)
            qs = qs.filter(created_at__gte=anchor.created_at).exclude(pk=anchor.pk)
        except (ValueError, Message.DoesNotExist):
            pass
    now = timezone.now()
    unread_ids = list(MessageReceipt.objects.filter(
        message__conversation=conversation,
        recipient=request.user,
        read_at__isnull=True,
        message__deleted_at__isnull=True,
        message__created_at__gte=membership.joined_at,
    ).exclude(message__sender=request.user).values_list("message_id", flat=True))
    if unread_ids:
        MessageReceipt.objects.filter(
            message_id__in=unread_ids, recipient=request.user, read_at__isnull=True,
        ).update(delivered_at=now, read_at=now)
        ConversationMember.objects.filter(
            conversation=conversation, user=request.user, is_active=True,
        ).update(last_read_at=now)
    return JsonResponse({
        "conversation_id": conversation.pk,
        "messages": [_message_payload(m) for m in qs.order_by("created_at", "pk")[:200]],
        "server_time": now.isoformat(),
    })


@login_required
@messaging_enabled_required
def conversation_detail(request, pk):
    conversation = _member_conversation_or_404(request.user, pk)
    if request.method == "POST":
        # Kept for no-JS form posts without AJAX.
        return send_message(request, pk)

    current_membership = conversation.members.get(user=request.user, is_active=True)
    now = timezone.now()
    MessageReceipt.objects.filter(
        message__conversation=conversation,
        recipient=request.user,
        read_at__isnull=True,
        message__deleted_at__isnull=True,
        message__created_at__gte=current_membership.joined_at,
    ).update(delivered_at=now, read_at=now)
    ConversationMember.objects.filter(
        conversation=conversation,
        user=request.user,
        is_active=True,
    ).update(last_read_at=now)
    messages_list = conversation.messages.filter(
        deleted_at__isnull=True,
        created_at__gte=current_membership.joined_at,
    ).select_related("sender").order_by("created_at", "pk")
    members = conversation.members.filter(is_active=True).select_related("user")
    unread_count = _unread_count_for(conversation, current_membership)
    active_member_ids = members.values_list("user_id", flat=True)
    eligible_users = (
        _eligible_group_users(request.user, request.GET.get("q", "").strip()).exclude(pk__in=active_member_ids)
        if conversation.conversation_type == Conversation.Type.GROUP
        and current_membership.role == ConversationMember.Role.ADMIN
        else User.objects.none()
    )
    last_message = messages_list.last()
    return render(request, "messaging/detail.html", {
        "conversation": conversation,
        "messages": messages_list,
        "members": members,
        "current_membership": current_membership,
        "unread_count": unread_count,
        "eligible_users": eligible_users,
        "member_query": request.GET.get("q", "").strip(),
        "membership_events": conversation.membership_events.select_related("member", "actor"),
        "last_message_id": last_message.pk if last_message else 0,
        "message_max_length": MESSAGE_MAX_LENGTH,
    })
