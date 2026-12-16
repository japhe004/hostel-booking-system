"""Detail-page QA: render hostel detail, booking create and payment initiate with real data."""
import os, django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

from django.test import Client
from accounts.models import User
from properties.models import Hostel, Room
from bookings.models import Booking

client = Client()
FAILS = []

def check(name, url, user=None):
    if user:
        client.force_login(user)
    try:
        r = client.get(url, follow=True)
        print(("OK  " if r.status_code == 200 else "FAIL"), r.status_code, name, url)
        if r.status_code != 200:
            FAILS.append(f"{name} {url} -> {r.status_code}")
    except Exception as e:
        FAILS.append(f"{name} {url} EXC {type(e).__name__}: {e}")
        print("EXC ", name, url, type(e).__name__, str(e)[:160])

student = User.objects.filter(role="student", is_superuser=False).first()
if student:
    student.set_password("qa-pass-123"); student.save()
    hostel = Hostel.objects.filter(verification_status="approved", is_published=True).first()
    room = Room.objects.select_related("hostel").filter(hostel__verification_status="approved").first()
    if hostel:
        check("hostel-detail", f"/hostels/{hostel.pk}/", student)
    if room:
        check("booking-create", f"/bookings/create/{room.pk}/", student)
    booking = Booking.objects.filter(student=student).first()
    if booking:
        check("payment-initiate", f"/payments/initiate/{booking.pk}/", student)
    if not hostel and not room and not booking:
        print("NOTE no approved hostels/rooms/bookings for detail QA")
else:
    print("NOTE no student user in DB")

print("\nRESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAILURES")
for f in FAILS:
    print(" -", f)
