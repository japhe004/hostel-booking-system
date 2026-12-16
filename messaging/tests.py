from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from properties.models import Hostel
from .models import (
    Conversation, ConversationMember, GroupMembershipEvent, Message, MessageReceipt,
)


@override_settings(MESSAGING_ENABLED=True)
class MessagingWorkflowTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username="message-student", password="SecurePass123!", role=User.Role.STUDENT,
        )
        self.other_student = User.objects.create_user(
            username="other-student", password="SecurePass123!", role=User.Role.STUDENT,
        )
        self.landlord = User.objects.create_user(
            username="message-landlord",
            password="SecurePass123!",
            role=User.Role.LANDLORD,
            landlord_status=User.LandlordStatus.APPROVED,
        )
        self.hostel = Hostel.objects.create(
            landlord=self.landlord,
            name="Messaging Test Hostel",
            description="A verified hostel",
            county="Nairobi",
            town="Nairobi",
            physical_location="Town centre",
            phone="0712345678",
            verification_status=Hostel.Verification.APPROVED,
            is_published=True,
        )

    # ---------- private conversations ----------

    def test_student_can_start_or_reopen_conversation_with_published_hostel_landlord(self):
        self.client.force_login(self.student)
        url = reverse("messaging:contact_landlord", args=[self.hostel.pk])

        first = self.client.post(url)
        self.assertEqual(first.status_code, 302)
        conversation = Conversation.objects.get()
        self.assertRedirects(first, reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(conversation.conversation_type, Conversation.Type.PRIVATE)
        self.assertSetEqual(
            set(conversation.participants.values_list("pk", flat=True)),
            {self.student.pk, self.landlord.pk},
        )

        second = self.client.post(url)
        self.assertRedirects(second, reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(Conversation.objects.count(), 1)

    def test_private_conversations_are_not_duplicated_between_same_pair(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        ConversationMember.objects.create(conversation=conversation, user=self.student)
        ConversationMember.objects.create(conversation=conversation, user=self.landlord)
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("messaging:new_private", args=["landlord"]),
            {"recipient_id": self.landlord.pk},
        )
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(
            Conversation.objects.filter(conversation_type=Conversation.Type.PRIVATE).count(), 1,
        )

    def test_nonparticipant_cannot_view_or_send_in_a_conversation(self):
        conversation = Conversation.objects.create(
            conversation_type=Conversation.Type.PRIVATE,
            name="Private thread",
        )
        conversation.participants.add(self.student, self.landlord)
        self.client.force_login(self.other_student)

        response = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(response.status_code, 404)

        post = self.client.post(
            reverse("messaging:send_message", args=[conversation.pk]),
            {"content": "sneaky"},
        )
        self.assertEqual(post.status_code, 404)
        self.assertEqual(Message.objects.count(), 0)

    def test_message_sending_persists_and_is_listed_in_history(self):
        conversation = Conversation.objects.create(
            conversation_type=Conversation.Type.PRIVATE,
        )
        conversation.participants.add(self.student, self.landlord)
        self.client.force_login(self.student)

        response = self.client.post(
            reverse("messaging:detail", args=[conversation.pk]),
            {"content": "Hello landlord"},
        )
        self.assertEqual(response.status_code, 302)
        message = Message.objects.get(conversation=conversation)
        self.assertEqual(message.content, "Hello landlord")
        self.assertEqual(message.sender, self.student)

        # Receipt created for the other participant
        self.assertTrue(
            MessageReceipt.objects.filter(message=message, recipient=self.landlord).exists()
        )

        self.client.force_login(self.landlord)
        history = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertContains(history, "Hello landlord")

    def test_empty_message_is_rejected(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        conversation.participants.add(self.student, self.landlord)
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("messaging:detail", args=[conversation.pk]),
            {"content": "   "},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Message.objects.count(), 0)

    def test_oversized_message_is_rejected(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        conversation.participants.add(self.student, self.landlord)
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("messaging:detail", args=[conversation.pk]),
            {"content": "x" * 4001},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Message.objects.count(), 0)

    def test_duplicate_client_message_id_is_ignored(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        conversation.participants.add(self.student, self.landlord)
        self.client.force_login(self.student)
        client_id = "3f2a0d10-8a5f-4a44-8a6f-1f4b2f1b6b6e"
        for _ in range(2):
            self.client.post(
                reverse("messaging:detail", args=[conversation.pk]),
                {"content": "once only", "client_message_id": client_id},
            )
        self.assertEqual(
            Message.objects.filter(conversation=conversation).count(), 1,
        )

    def test_conversation_history_survives_logout_and_new_session(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        conversation.participants.add(self.student, self.landlord)
        Message.objects.create(conversation=conversation, sender=self.student, content="Persisted")

        self.client.force_login(self.landlord)
        first = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertContains(first, "Persisted")
        self.client.logout()
        self.client.force_login(self.landlord)
        second = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertContains(second, "Persisted")

    # ---------- navigation & eligibility ----------

    def test_every_role_gets_all_individual_chat_options_and_group_creation(self):
        administrator = User.objects.create_user(
            username="interface-admin", password="SecurePass123!", role=User.Role.ADMIN,
        )
        for user in (self.student, self.landlord, administrator):
            self.client.force_login(user)
            response = self.client.get(reverse("messaging:inbox"))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Students")
            self.assertContains(response, "Landlords")
            self.assertContains(response, "Administrators")
            self.assertContains(response, "Create a group")

    def test_student_can_start_private_chat_with_any_role_including_students(self):
        self.client.force_login(self.student)
        for role in ("student", "landlord", "admin"):
            response = self.client.get(reverse("messaging:new_private", args=[role]))
            self.assertEqual(response.status_code, 200)
        self.assertContains(
            self.client.get(reverse("messaging:new_private", args=["student"])),
            self.other_student.username,
        )

    def test_superuser_with_student_role_is_presented_as_an_administrator(self):
        superuser = User.objects.create_user(
            username="japhoy", password="SecurePass123!", role=User.Role.STUDENT,
            is_superuser=True, is_staff=True,
        )
        self.client.force_login(self.student)
        students = self.client.get(reverse("messaging:new_private", args=["student"]))
        administrators = self.client.get(reverse("messaging:new_private", args=["admin"]))
        self.assertNotContains(students, superuser.username)
        self.assertContains(administrators, superuser.username)
        self.assertContains(administrators, "Administrator")
        self.assertEqual(superuser.get_messaging_role_display(), "Administrator")

    def test_all_roles_can_start_private_chats_with_all_roles(self):
        administrator = User.objects.create_user(
            username="private-admin", password="SecurePass123!", role=User.Role.ADMIN,
        )
        landlord_two = User.objects.create_user(
            username="landlord-two", password="SecurePass123!", role=User.Role.LANDLORD,
            landlord_status=User.LandlordStatus.APPROVED,
        )
        scenarios = (
            (self.student, "student", self.other_student),
            (self.student, "admin", administrator),
            (self.student, "landlord", self.landlord),
            (self.landlord, "student", self.student),
            (self.landlord, "landlord", landlord_two),
            (self.landlord, "admin", administrator),
            (administrator, "student", self.student),
            (administrator, "landlord", self.landlord),
            (administrator, "admin", User.objects.create_user(
                username="private-admin-two", password="SecurePass123!", role=User.Role.ADMIN,
            )),
        )
        for sender, role, recipient in scenarios:
            self.client.force_login(sender)
            response = self.client.post(
                reverse("messaging:new_private", args=[role]),
                {"recipient_id": recipient.pk},
            )
            self.assertEqual(response.status_code, 302)
            conversation = Conversation.objects.get(
                conversation_type=Conversation.Type.PRIVATE,
                members__user=sender,
                members__is_active=True,
            )
            self.assertSetEqual(
                set(conversation.participants.values_list("pk", flat=True)),
                {sender.pk, recipient.pk},
            )
            conversation.delete()

    # ---------- groups ----------

    def test_group_creator_can_create_group_and_only_members_can_open_it(self):
        administrator = User.objects.create_user(
            username="group-admin", password="SecurePass123!", role=User.Role.ADMIN,
        )
        self.client.force_login(administrator)
        form_response = self.client.get(reverse("messaging:create_group"))
        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, self.student.get_full_name() or self.student.username)
        response = self.client.post(reverse("messaging:create_group"), {
            "name": "Study group",
            "description": "Planning",
            "participants": [self.student.pk, self.landlord.pk],
        })
        conversation = Conversation.objects.get(name="Study group")
        self.assertRedirects(response, reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(conversation.conversation_type, Conversation.Type.GROUP)
        self.assertEqual(conversation.members.filter(is_active=True).count(), 3)
        self.assertTrue(conversation.members.get(user=administrator).role == ConversationMember.Role.ADMIN)
        self.assertEqual(conversation.membership_events.count(), 3)
        self.client.force_login(self.other_student)
        denied = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(denied.status_code, 404)

    def test_student_and_landlord_can_create_mixed_role_groups(self):
        administrator = User.objects.create_user(
            username="mixed-admin", password="SecurePass123!", role=User.Role.ADMIN,
        )
        scenarios = (
            (self.student, [self.other_student, self.landlord, administrator]),
            (self.landlord, [self.student, self.other_student, administrator]),
        )
        for creator, participants in scenarios:
            self.client.force_login(creator)
            response = self.client.post(reverse("messaging:create_group"), {
                "name": f"Mixed group {creator.username}",
                "description": "Mixed roles are allowed.",
                "participants": [person.pk for person in participants],
            })
            self.assertEqual(response.status_code, 302)
            conversation = Conversation.objects.get(name=f"Mixed group {creator.username}")
            self.assertSetEqual(
                set(conversation.participants.values_list("pk", flat=True)),
                {creator.pk, *(person.pk for person in participants)},
            )

    def test_new_group_members_cannot_read_messages_from_before_they_joined(self):
        administrator = User.objects.create_user(
            username="history-admin", password="SecurePass123!", role=User.Role.ADMIN,
        )
        conversation = Conversation.objects.create(
            conversation_type=Conversation.Type.GROUP,
            name="History boundary",
            created_by=self.student,
        )
        ConversationMember.objects.create(
            conversation=conversation, user=self.student, role=ConversationMember.Role.ADMIN,
        )
        old_message = Message.objects.create(
            conversation=conversation, sender=self.student,
            content="old-secret-message",
        )
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("messaging:manage_group_members", args=[conversation.pk, "add"]),
            {"user_ids": [administrator.pk]},
        )
        self.assertEqual(response.status_code, 302)
        self.client.force_login(administrator)
        response = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, old_message.content)
        self.assertFalse(
            response.context["messages"].filter(pk=old_message.pk).exists()
        )

    def test_membership_history_records_join_and_leave(self):
        conversation = Conversation.objects.create(
            conversation_type=Conversation.Type.GROUP,
            name="Lifecycle",
            created_by=self.student,
        )
        ConversationMember.objects.create(
            conversation=conversation, user=self.student, role=ConversationMember.Role.ADMIN,
        )
        ConversationMember.objects.create(conversation=conversation, user=self.landlord)
        self.client.force_login(self.landlord)
        response = self.client.post(reverse("messaging:leave_group", args=[conversation.pk]))
        self.assertEqual(response.status_code, 302)
        event = conversation.membership_events.latest("created_at")
        self.assertEqual(event.action, GroupMembershipEvent.Action.LEFT)
        self.assertEqual(event.member, self.landlord)
        self.client.force_login(self.landlord)
        leaver_denied = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(leaver_denied.status_code, 404)
        self.client.force_login(self.student)
        denied = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(denied.status_code, 200)

    def test_removed_group_member_loses_access(self):
        conversation = Conversation.objects.create(
            conversation_type=Conversation.Type.GROUP,
            name="Removal",
            created_by=self.student,
        )
        ConversationMember.objects.create(
            conversation=conversation, user=self.student, role=ConversationMember.Role.ADMIN,
        )
        ConversationMember.objects.create(conversation=conversation, user=self.landlord)
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("messaging:manage_group_members", args=[conversation.pk, "remove"]),
            {"user_id": self.landlord.pk},
        )
        self.assertEqual(response.status_code, 302)
        event = conversation.membership_events.latest("created_at")
        self.assertEqual(event.action, GroupMembershipEvent.Action.REMOVED)
        self.client.force_login(self.landlord)
        denied = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(denied.status_code, 404)

    def test_group_membership_can_be_managed_only_by_group_admin(self):
        conversation = Conversation.objects.create(
            conversation_type=Conversation.Type.GROUP,
            name="Study group",
            created_by=self.student,
        )
        ConversationMember.objects.create(
            conversation=conversation, user=self.student, role=ConversationMember.Role.ADMIN,
        )
        ConversationMember.objects.create(conversation=conversation, user=self.landlord)
        self.client.force_login(self.landlord)
        denied = self.client.post(
            reverse("messaging:manage_group_members", args=[conversation.pk, "remove"]),
            {"user_id": self.student.pk},
        )
        self.assertRedirects(denied, reverse("messaging:detail", args=[conversation.pk]))
        self.assertTrue(conversation.members.get(user=self.student).is_active)

    # ---------- unread / receipts ----------

    def test_reading_conversation_marks_unread_messages_read(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        conversation.participants.add(self.student, self.landlord)
        message = Message.objects.create(
            conversation=conversation, sender=self.landlord,
            content="unread until opened",
        )
        receipt = MessageReceipt.objects.create(message=message, recipient=self.student)
        self.client.force_login(self.student)
        response = self.client.get(reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(response.status_code, 200)
        receipt.refresh_from_db()
        self.assertIsNotNone(receipt.delivered_at)
        self.assertIsNotNone(receipt.read_at)

    def test_inbox_shows_unread_count_and_latest_message_preview(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        conversation.participants.add(self.student, self.landlord)
        Message.objects.create(
            conversation=conversation, sender=self.landlord,
            content="Latest preview text",
        )
        self.client.force_login(self.student)
        response = self.client.get(reverse("messaging:inbox"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Latest preview text")
        self.assertContains(response, "1")

    def test_messages_api_only_serves_participants(self):
        conversation = Conversation.objects.create(conversation_type=Conversation.Type.PRIVATE)
        conversation.participants.add(self.student, self.landlord)
        Message.objects.create(conversation=conversation, sender=self.landlord, content="secret")
        self.client.force_login(self.other_student)
        response = self.client.get(reverse("messaging:messages_api", args=[conversation.pk]))
        self.assertEqual(response.status_code, 404)

        self.client.force_login(self.student)
        response = self.client.get(reverse("messaging:messages_api", args=[conversation.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "secret")

    def test_support_group_with_multiple_administrators(self):
        first_admin = User.objects.create_user(
            username="first-admin", password="SecurePass123!", role=User.Role.ADMIN,
        )
        second_admin = User.objects.create_user(
            username="second-admin", password="SecurePass123!", role=User.Role.ADMIN,
        )
        self.client.force_login(self.landlord)

        response = self.client.post(reverse("messaging:contact_administrators"))

        conversation = Conversation.objects.get()
        self.assertRedirects(response, reverse("messaging:detail", args=[conversation.pk]))
        self.assertEqual(conversation.conversation_type, Conversation.Type.GROUP)
        self.assertSetEqual(
            set(conversation.participants.values_list("pk", flat=True)),
            {self.landlord.pk, first_admin.pk, second_admin.pk},
        )

    @override_settings(MESSAGING_ENABLED=False)
    def test_messaging_http_routes_are_disabled_when_disabled_setting(self):
        self.client.force_login(self.student)

        response = self.client.get(reverse("messaging:inbox"))

        self.assertEqual(response.status_code, 503)
