import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from accounts.models import LandlordApplicationEvent, User
from accounts.models import LandlordRemovalEvent
from payments.models import Withdrawal
from properties.models import Hostel, HostelReviewEvent


class LandlordApprovalTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="review-admin",
            password="SecurePass123!",
            role=User.Role.ADMIN,
        )
        self.landlord = User.objects.create_user(
            username="new-owner",
            first_name="Nia",
            last_name="Wanjiku",
            email="nia@example.test",
            password="SecurePass123!",
            role=User.Role.LANDLORD,
            phone="0712345678",
        )
        self.client.force_login(self.admin)

    def review_url(self):
        return reverse(
            "administration:landlord_application_detail",
            kwargs={"pk": self.landlord.pk},
        )

    def test_admin_dashboard_uses_database_statistics_and_shows_application(self):
        response = self.client.get(reverse("administration:dashboard"))

        self.assertContains(response, "Nia Wanjiku")
        self.assertContains(response, "1 awaiting approval")
        self.assertContains(response, "Payments received")
        self.assertEqual(response.context["total_landlords"], 1)
        self.assertEqual(response.context["pending_landlords"], 1)

    def test_approval_records_admin_time_history_and_notification(self):
        response = self.client.post(self.review_url(), {"action": "approve", "note": ""})

        self.assertRedirects(response, self.review_url())
        self.landlord.refresh_from_db()
        application = self.landlord.landlord_application
        self.assertEqual(self.landlord.landlord_status, User.LandlordStatus.APPROVED)
        self.assertEqual(application.reviewed_by, self.admin)
        self.assertIsNotNone(application.reviewed_at)
        event = LandlordApplicationEvent.objects.get(
            application=application,
            actor=self.admin,
        )
        self.assertEqual(event.actor, self.admin)
        self.assertEqual(event.status, User.LandlordStatus.APPROVED)
        self.assertTrue(self.landlord.notifications.filter(title="Landlord application approved").exists())

    def test_rejection_requires_reason_and_reason_is_shown_to_landlord(self):
        self.assertContains(self.client.get(self.review_url()), "Dismiss landlord request")
        response = self.client.post(self.review_url(), {"action": "reject", "note": ""})
        self.assertEqual(response.status_code, 200)
        self.landlord.refresh_from_db()
        self.assertEqual(self.landlord.landlord_status, User.LandlordStatus.PENDING)

        response = self.client.post(
            self.review_url(),
            {"action": "reject", "note": "The ownership document is unreadable."},
        )
        self.assertRedirects(response, self.review_url())
        self.landlord.refresh_from_db()
        self.assertEqual(self.landlord.landlord_status, User.LandlordStatus.REJECTED)
        self.assertEqual(
            self.landlord.landlord_application.rejection_reason,
            "The ownership document is unreadable.",
        )

        self.client.force_login(self.landlord)
        dashboard = self.client.get(reverse("accounts:dashboard"))
        self.assertContains(dashboard, "The ownership document is unreadable.")

    def test_information_request_can_be_resubmitted_to_pending(self):
        response = self.client.post(
            self.review_url(),
            {"action": "request_information", "note": "Upload a current identity document."},
        )
        self.assertRedirects(response, self.review_url())
        self.landlord.refresh_from_db()
        self.assertEqual(
            self.landlord.landlord_status,
            User.LandlordStatus.INFORMATION_REQUESTED,
        )
        self.assertTrue(
            self.landlord.notifications.filter(title="More information requested").exists()
        )

        self.client.force_login(self.landlord)
        response = self.client.post(reverse("accounts:landlord_application"), {
            "national_id": "87654321",
            "hostel_name": "Nakuru Student Homes",
            "county": "Nakuru",
            "location": "Nakuru Town",
            "ownership_information": "Authorized property manager.",
            "identity_document": SimpleUploadedFile(
                "current-identity.pdf",
                b"%PDF-1.4 current identity",
                content_type="application/pdf",
            ),
            "ownership_document": SimpleUploadedFile(
                "authorization.pdf",
                b"%PDF-1.4 authorization",
                content_type="application/pdf",
            ),
        })
        self.assertRedirects(response, reverse("accounts:dashboard"))
        self.landlord.refresh_from_db()
        self.assertEqual(self.landlord.landlord_status, User.LandlordStatus.PENDING)
        self.assertEqual(
            self.landlord.landlord_application.hostel_name,
            "Nakuru Student Homes",
        )
        self.assertEqual(self.landlord.landlord_application.county, "Nakuru")
        self.assertTrue(
            LandlordApplicationEvent.objects.filter(
                application=self.landlord.landlord_application,
                previous_status=User.LandlordStatus.INFORMATION_REQUESTED,
                status=User.LandlordStatus.PENDING,
            ).exists()
        )

    def test_private_identity_documents_are_only_available_to_admins(self):
        application = self.landlord.landlord_application
        field_storage = application._meta.get_field("identity_document").storage
        original_location = field_storage.location
        with tempfile.TemporaryDirectory() as private_dir:
            field_storage.location = private_dir
            try:
                application.identity_document = SimpleUploadedFile(
                    "identity.pdf",
                    b"%PDF-1.4 test document",
                    content_type="application/pdf",
                )
                application.save()
                document_url = reverse(
                    "administration:landlord_document",
                    kwargs={"pk": self.landlord.pk, "document": "identity_document"},
                )
                response = self.client.get(document_url)
                self.assertEqual(response.status_code, 200)
                response.close()
                self.client.force_login(self.landlord)
                self.assertEqual(self.client.get(document_url).status_code, 403)
            finally:
                field_storage.location = original_location

    def test_non_admin_roles_cannot_open_admin_pages(self):
        student = User.objects.create_user(username="ordinary-student", password="SecurePass123!")
        self.client.force_login(student)
        self.assertEqual(
            self.client.get(reverse("administration:review_landlords")).status_code,
            403,
        )
        self.client.force_login(self.landlord)
        self.assertEqual(
            self.client.get(reverse("administration:dashboard")).status_code,
            403,
        )

    def test_admin_can_suspend_landlord_and_revoke_public_access(self):
        response = self.client.post(
            reverse(
                "administration:landlord_status",
                kwargs={
                    "pk": self.landlord.pk,
                    "status": User.LandlordStatus.SUSPENDED,
                },
            ),
            {"note": "Policy violation."},
        )

        self.assertRedirects(response, reverse("administration:review_landlords"))
        self.landlord.refresh_from_db()
        self.assertEqual(self.landlord.landlord_status, User.LandlordStatus.SUSPENDED)
        self.assertFalse(self.landlord.is_active)
        self.assertTrue(
            self.landlord.notifications.filter(title="Landlord account suspended").exists()
        )

    def test_admin_can_permanently_delete_landlord_without_protected_records(self):
        landlord_id = self.landlord.pk
        response = self.client.post(
            reverse("administration:delete_landlord", kwargs={"pk": landlord_id}),
        )

        self.assertRedirects(response, reverse("administration:review_landlords"))
        self.assertFalse(User.objects.filter(pk=landlord_id).exists())
        self.assertTrue(
            LandlordRemovalEvent.objects.filter(
                administrator=self.admin,
                landlord_user_id=landlord_id,
            ).exists()
        )

    def test_permanent_deletion_is_blocked_by_protected_financial_records(self):
        Withdrawal.objects.create(
            landlord=self.landlord,
            amount="250.00",
            phone="0712345678",
        )

        response = self.client.post(
            reverse("administration:delete_landlord", kwargs={"pk": self.landlord.pk}),
            follow=True,
        )

        self.assertEqual(
            response.redirect_chain,
            [(self.review_url(), 302)],
        )
        self.assertTrue(User.objects.filter(pk=self.landlord.pk).exists())
        self.assertFalse(LandlordRemovalEvent.objects.filter(
            landlord_user_id=self.landlord.pk,
        ).exists())
        self.assertContains(response, "Suspend access instead")

    def test_landlord_application_search_filter_and_pagination(self):
        for index in range(17):
            User.objects.create_user(
                username=f"owner-{index}",
                password="SecurePass123!",
                role=User.Role.LANDLORD,
            )
        response = self.client.get(reverse("administration:review_landlords"), {
            "status": User.LandlordStatus.PENDING,
            "q": "owner-1",
        })
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(response.context["page_obj"]), 15)
        self.assertContains(response, "owner-1")

    def test_admin_navigation_pages_render(self):
        hostel = Hostel.objects.create(
            landlord=self.landlord,
            name="Navigation Test Hostel",
            description="Test listing",
            county="Kisii",
            town="Kisii",
            physical_location="Campus road",
            phone="0712345678",
        )
        urls = [
            reverse("administration:dashboard"),
            reverse("administration:students"),
            reverse("administration:review_landlords"),
            self.review_url(),
            reverse("administration:review_hostels"),
            reverse("administration:hostel_detail", kwargs={"pk": hostel.pk}),
            reverse("administration:bookings"),
            reverse("administration:financials"),
            reverse("administration:financials") + "?view=commissions",
            reverse("administration:financials") + "?view=balances",
            reverse("administration:financials") + "?view=withdrawals",
            reverse("administration:reports"),
            reverse("administration:disputes"),
            reverse("accounts:notifications"),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class HostelApprovalTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="hostel-review-admin",
            password="SecurePass123!",
            role=User.Role.ADMIN,
        )
        self.landlord = User.objects.create_user(
            username="pending-hostel-owner",
            password="SecurePass123!",
            role=User.Role.LANDLORD,
        )
        self.hostel = Hostel.objects.create(
            landlord=self.landlord,
            name="Unapproved Owner Hostel",
            description="A hostel awaiting review.",
            county="Kisii",
            town="Kisii",
            physical_location="Campus road",
            phone="0712345678",
        )
        self.client.force_login(self.admin)

    def test_hostel_cannot_be_approved_before_landlord(self):
        response = self.client.post(
            reverse(
                "administration:hostel_action",
                kwargs={"pk": self.hostel.pk, "action": "approve"},
            ),
            {"return_to": "dashboard"},
        )

        self.assertRedirects(
            response,
            reverse("administration:hostel_detail", kwargs={"pk": self.hostel.pk}),
        )
        self.hostel.refresh_from_db()
        self.assertEqual(self.hostel.verification_status, Hostel.Verification.PENDING)
        self.assertFalse(self.hostel.is_published)

    def test_hostel_approval_is_separate_and_notifies_landlord(self):
        self.landlord.landlord_status = User.LandlordStatus.APPROVED
        self.landlord.save(update_fields=["landlord_status"])
        response = self.client.post(
            reverse(
                "administration:hostel_action",
                kwargs={"pk": self.hostel.pk, "action": "approve"},
            ),
            {"return_to": "dashboard"},
        )

        self.assertRedirects(response, reverse("administration:dashboard"))
        self.hostel.refresh_from_db()
        self.assertEqual(self.hostel.verification_status, Hostel.Verification.APPROVED)
        self.assertTrue(self.hostel.is_published)
        self.assertTrue(
            HostelReviewEvent.objects.filter(hostel=self.hostel, actor=self.admin).exists()
        )
        self.assertTrue(
            self.landlord.notifications.filter(title="Hostel listing approved").exists()
        )

    def test_rejected_hostel_requires_a_review_note(self):
        response = self.client.post(
            reverse("administration:hostel_detail", kwargs={"pk": self.hostel.pk}),
            {"action": "reject", "note": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.hostel.refresh_from_db()
        self.assertEqual(self.hostel.verification_status, Hostel.Verification.PENDING)
