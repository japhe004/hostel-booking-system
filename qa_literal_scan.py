"""Scan rendered pages for literal Django template expressions ({{ ... }}, {% ... %})."""
import os, re, django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

from django.test import Client
from accounts.models import User
from properties.models import Hostel, Room
from bookings.models import Booking

VAR_RE = re.compile(r"\{\{\s*[a-zA-Z_][^}]*\}\}")
TAG_RE = re.compile(r"\{%[^%]*%\}")

client = Client()
def make(username, role, status="approved", superuser=False):
    user, _ = User.objects.get_or_create(
        username=f"_qa_scan_{username}",
        defaults={"role": role, "landlord_status": status, "is_active": True},
    )
    user.is_superuser = superuser
    user.is_staff = superuser
    user.is_active = True
    user.save()
    return user

student = make("stud", "student")
landlord = make("land", "landlord")
admin = make("adm", "admin", superuser=True)
hostel = Hostel.objects.filter(verification_status="approved", is_published=True).select_related("landlord").first()
room = Room.objects.filter(hostel=hostel).first() if hostel else None
booking = Booking.objects.filter(student=student).first()

URLS = [
    ("anon", None, ["/", "/hostels/", "/accounts/login/", "/accounts/register/", "/accounts/password-reset/"]),
    ("student", student, ["/accounts/dashboard/", "/accounts/notifications/", "/messages/",
                          "/messages/new/student/", "/messages/new/landlord/", "/messages/new/admin/",
                          "/messages/groups/new/"]),
    ("landlord", landlord, ["/accounts/dashboard/", "/manage/hostels/", "/manage/hostels/add/", "/messages/"]),
    ("admin", admin, ["/administration/dashboard/", "/administration/students/", "/administration/landlords/",
                      "/administration/hostels/", "/administration/bookings/",
                      "/administration/financials/?view=payments", "/administration/financials/?view=commissions",
                      "/administration/financials/?view=balances", "/administration/financials/?view=withdrawals",
                      "/administration/disputes/", "/administration/reports/", "/messages/"]),
]
if hostel:
    URLS[0][2].append(f"/hostels/{hostel.pk}/")
    URLS[1][2].append(f"/hostels/{hostel.pk}/")
    URLS[3][2].append(f"/administration/hostels/{hostel.pk}/review/")
if room:
    URLS[1][2].append(f"/bookings/create/{room.pk}/")
if booking:
    URLS[1][2].append(f"/payments/initiate/{booking.pk}/")

AFECTED = []
for who, user, paths in URLS:
    if user:
        client.force_login(user)
    for path in paths:
        try:
            r = client.get(path, follow=True)
        except Exception as e:
            print("EXC ", who, path, type(e).__name__, str(e)[:120])
            AFECTED.append((who, path, "EXC", str(e)[:80]))
            continue
        html = r.content.decode(r.charset or "utf-8", "replace")
        vars_found = VAR_RE.findall(html)
        tags_found = TAG_RE.findall(html)
        if vars_found or tags_found:
            sample = (vars_found[:5] or tags_found[:5])
            print("LITERAL", who, path, "->", sample)
            AFECTED.append((who, path, vars_found[:3], tags_found[:3]))
        elif r.status_code != 200:
            print("HTTP ", r.status_code, who, path)
        else:
            print("clean", who, path)

print("\nAFFECTED PAGES:", len(AFECTED))
for row in AFECTED:
    print(" -", row)
