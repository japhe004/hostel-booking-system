import io
import tempfile

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from .models import Hostel, HostelImage


class HostelSubmissionTests(TestCase):
    def setUp(self):
        self.landlord = User.objects.create_user(
            username="approved-hostel-owner",
            password="SecurePass123!",
            role=User.Role.LANDLORD,
            landlord_status=User.LandlordStatus.APPROVED,
        )
        self.client.force_login(self.landlord)

    def test_approved_landlord_submits_photos_and_room_category_quantities(self):
        image_buffer = io.BytesIO()
        Image.new("RGB", (2, 2), color="blue").save(image_buffer, format="PNG")

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("create_hostel"),
                    {
                        "name": "Acacia Residence",
                        "description": "Student accommodation near campus.",
                        "county": "Kisii",
                        "town": "Kisii",
                        "physical_location": "Campus road",
                        "phone": "0712345678",
                        "bedsitter_count": 4,
                        "single_room_count": 3,
                        "one_bedroom_count": 2,
                        "two_bedroom_count": 1,
                        "images": SimpleUploadedFile(
                            "hostel.png",
                            image_buffer.getvalue(),
                            content_type="image/png",
                        ),
                    },
                )

                self.assertRedirects(response, reverse("manage_hostels"))
                hostel = Hostel.objects.get(name="Acacia Residence")
                self.assertEqual(hostel.bedsitter_count, 4)
                self.assertEqual(hostel.single_room_count, 3)
                self.assertEqual(hostel.one_bedroom_count, 2)
                self.assertEqual(hostel.two_bedroom_count, 1)
                self.assertEqual(HostelImage.objects.filter(hostel=hostel).count(), 1)
                self.assertEqual(hostel.verification_status, Hostel.Verification.PENDING)
                self.assertFalse(hostel.is_published)
                self.assertEqual(
                    self.client.get(reverse("property_detail", kwargs={"pk": hostel.pk})).status_code,
                    404,
                )
                self.assertNotContains(self.client.get(reverse("property_list")), hostel.name)
                admin = User.objects.create_user(
                    username="hostel-reviewer",
                    password="SecurePass123!",
                    role=User.Role.ADMIN,
                )
                self.client.force_login(admin)
                approval_response = self.client.post(
                    reverse("administration:hostel_detail", kwargs={"pk": hostel.pk}),
                    {"action": "approve", "note": "Listing verified."},
                )
                self.assertRedirects(
                    approval_response,
                    reverse("administration:hostel_detail", kwargs={"pk": hostel.pk}),
                )
                hostel.refresh_from_db()
                self.assertEqual(hostel.verification_status, Hostel.Verification.APPROVED)
                self.assertTrue(hostel.is_published)
                public_response = self.client.get(
                    reverse("property_detail", kwargs={"pk": hostel.pk})
                )
                self.assertEqual(public_response.status_code, 200)
                self.assertContains(self.client.get(reverse("property_list")), hostel.name)
                self.assertContains(public_response, "Bedsitters")
                self.assertContains(public_response, "Acacia Residence")

                self.client.logout()
                detail_url = reverse("property_detail", kwargs={"pk": hostel.pk})
                guest_response = self.client.get(detail_url)
                self.assertRedirects(
                    guest_response,
                    f"{reverse('accounts:login')}?next={detail_url}",
                    fetch_redirect_response=False,
                )
                self.assertContains(
                    self.client.get(reverse("property_list")),
                    "Log in to view details",
                )

                student = User.objects.create_user(
                    username="hostel-viewing-student",
                    password="SecurePass123!",
                    role=User.Role.STUDENT,
                )
                self.client.force_login(student)
                self.assertEqual(self.client.get(detail_url).status_code, 200)
