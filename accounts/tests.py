from django.test import TestCase
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from .models import User
from properties.models import Hostel


class LogoutTests(TestCase):
    def test_logout_shows_confirmation_and_clears_session(self):
        user = User.objects.create_user(username="student", password="test-pass-12345")
        self.client.force_login(user)

        response = self.client.post(reverse("accounts:logout"), follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You have logged out")
        self.assertContains(response, reverse("accounts:login"), html=False)
        self.assertContains(response, reverse("home"), html=False)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.assertRedirects(response, reverse("accounts:logged_out"))


class RoleAccessTests(TestCase):
    def test_student_and_landlord_usernames_appear_in_top_navigation(self):
        for role, username in (
            (User.Role.STUDENT, "student-nav-name"),
            (User.Role.LANDLORD, "landlord-nav-name"),
        ):
            with self.subTest(role=role):
                user = User.objects.create_user(
                    username=username,
                    password="test-pass-12345",
                    role=role,
                )
                self.client.force_login(user)
                response = self.client.get(reverse("home"))
                self.assertContains(
                    response,
                    f'<span class="navbar-text small me-1" aria-label="Signed in as {username}">Hey, <strong>{username}</strong></span>',
                )
                self.client.logout()

    def test_landlord_registration_creates_pending_application_and_notifications(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "new-landlord",
            "first_name": "Amina",
            "last_name": "Owner",
            "email": "amina@example.test",
            "phone": "0712345678",
            "role": User.Role.LANDLORD,
            "national_id": "12345678",
            "hostel_name": "Acacia Student Residence",
            "county": "Kisii",
            "location": "Kisii Town",
            "ownership_information": "Owner of the property",
            "identity_document": SimpleUploadedFile(
                "identity.pdf", b"%PDF-1.4 identity", content_type="application/pdf"
            ),
            "ownership_document": SimpleUploadedFile(
                "ownership.pdf", b"%PDF-1.4 ownership", content_type="application/pdf"
            ),
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        })

        self.assertRedirects(response, reverse("accounts:dashboard"))
        landlord = User.objects.get(username="new-landlord")
        self.assertEqual(landlord.landlord_status, User.LandlordStatus.PENDING)
        self.assertEqual(landlord.landlord_application.national_id, "12345678")
        self.assertEqual(landlord.landlord_application.hostel_name, "Acacia Student Residence")
        self.assertEqual(landlord.landlord_application.county, "Kisii")
        self.assertTrue(landlord.notifications.filter(title="Landlord application submitted").exists())
        self.assertTrue(landlord.landlord_application.history.exists())

    def test_landlord_registration_requires_all_verification_requirements(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "incomplete-landlord",
            "first_name": "Amina",
            "last_name": "Owner",
            "email": "amina-incomplete@example.test",
            "phone": "0712345678",
            "role": User.Role.LANDLORD,
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="incomplete-landlord").exists())
        for field_name in (
            "national_id",
            "hostel_name",
            "county",
            "location",
            "ownership_information",
            "identity_document",
            "ownership_document",
        ):
            with self.subTest(field=field_name):
                self.assertIn(field_name, response.context["form"].errors)

    def test_student_registration_does_not_require_landlord_documents(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "new-student",
            "first_name": "Nia",
            "last_name": "Student",
            "email": "nia@example.test",
            "phone": "0712345678",
            "role": User.Role.STUDENT,
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        })

        self.assertRedirects(response, reverse("accounts:dashboard"))
        self.assertTrue(User.objects.filter(username="new-student", role=User.Role.STUDENT).exists())

    def test_admin_page_link_is_visible_in_navigation(self):
        administrator = User.objects.create_user(
            username="nav-admin", password="test-pass-12345", role=User.Role.ADMIN,
        )
        self.client.force_login(administrator)
        response = self.client.get(reverse("home"))

        self.assertContains(
            response,
            f'href="{reverse("administration:dashboard")}"',
        )
        self.assertContains(response, "Administration")

    def test_student_can_access_student_dashboard_without_approval(self):
        student = User.objects.create_user(username="student1", password="test-pass-12345")
        self.client.force_login(student)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student dashboard")

    def test_landlord_must_be_approved_before_hostel_management(self):
        landlord = User.objects.create_user(
            username="landlord1",
            password="test-pass-12345",
            role=User.Role.LANDLORD,
        )
        self.client.force_login(landlord)

        dashboard = self.client.get(reverse("accounts:dashboard"))
        manage = self.client.get(reverse("manage_hostels"))

        self.assertContains(dashboard, "Welcome to Hostel Kenya!")
        self.assertContains(dashboard, "Please wait for admin approval")
        self.assertRedirects(manage, reverse("accounts:dashboard"))

    def test_admin_can_approve_landlord(self):
        landlord = User.objects.create_user(
            username="landlord2",
            password="test-pass-12345",
            role=User.Role.LANDLORD,
        )
        administrator = User.objects.create_user(
            username="admin1",
            password="test-pass-12345",
            role=User.Role.ADMIN,
        )
        self.client.force_login(administrator)

        response = self.client.post(
            reverse(
                "administration:landlord_status",
                kwargs={"pk": landlord.pk, "status": User.LandlordStatus.APPROVED},
            ),
            {"return_to": "dashboard"},
        )

        landlord.refresh_from_db()
        self.assertRedirects(response, reverse("administration:dashboard"))
        self.assertEqual(landlord.landlord_status, User.LandlordStatus.APPROVED)

        self.client.force_login(landlord)
        self.assertEqual(self.client.get(reverse("manage_hostels")).status_code, 200)

    def test_admin_can_approve_landlord_and_hostel_from_dashboard(self):
        administrator = User.objects.create_user(
            username="admin3",
            password="test-pass-12345",
            role=User.Role.ADMIN,
        )
        landlord = User.objects.create_user(
            username="landlord3",
            password="test-pass-12345",
            role=User.Role.LANDLORD,
        )
        hostel = Hostel.objects.create(
            landlord=landlord,
            name="Campus View",
            description="Student accommodation",
            county="Kisii",
            town="Kisii",
            physical_location="Main road",
            phone="0712345678",
        )
        self.client.force_login(administrator)

        dashboard = self.client.get(reverse("administration:dashboard"))
        self.assertContains(dashboard, "Approve")
        self.assertContains(
            dashboard,
            reverse("administration:landlord_application_detail", kwargs={"pk": landlord.pk}),
        )
        self.assertContains(
            dashboard,
            reverse("administration:hostel_detail", kwargs={"pk": hostel.pk}),
        )

        landlord_response = self.client.post(
            reverse(
                "administration:landlord_status",
                kwargs={"pk": landlord.pk, "status": User.LandlordStatus.APPROVED},
            ),
            {"return_to": "dashboard"},
        )
        hostel_response = self.client.post(
            reverse(
                "administration:hostel_action",
                kwargs={"pk": hostel.pk, "action": "approve"},
            ),
            {"return_to": "dashboard"},
        )

        landlord.refresh_from_db()
        hostel.refresh_from_db()
        self.assertRedirects(landlord_response, reverse("administration:dashboard"))
        self.assertRedirects(hostel_response, reverse("administration:dashboard"))
        self.assertEqual(landlord.landlord_status, User.LandlordStatus.APPROVED)
        self.assertTrue(hostel.is_published)

    def test_admin_dashboard_is_linked_in_navigation(self):
        administrator = User.objects.create_user(
            username="admin2",
            password="test-pass-12345",
            role=User.Role.ADMIN,
        )
        self.client.force_login(administrator)

        response = self.client.get(reverse("administration:dashboard"))

        self.assertContains(
            response,
            f'href="{reverse("administration:dashboard")}"',
        )
        self.assertContains(response, "Administration")
        self.assertContains(response, "Platform overview")
