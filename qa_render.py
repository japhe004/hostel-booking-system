"""Render every major page with real requests to catch runtime template errors."""
import os, django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

from django.test import Client
from accounts.models import User
from properties.models import Hostel, Room

client = Client()

FAILS = []

def check(name, url, user=None):
    if user:
        client.force_login(user)
    try:
        r = client.get(url, follow=True)
        ok = r.status_code == 200
        if not ok:
            FAILS.append(f"{name} {url} -> {r.status_code}")
        print(("OK  " if ok else "FAIL"), r.status_code, name, url)
    except Exception as e:
        FAILS.append(f"{name} {url} EXC {type(e).__name__}: {e}")
        print("EXC ", name, url, type(e).__name__, str(e)[:160])

# anonymous pages
for name, url in [
    ("home", "/"), ("list", "/hostels/"), ("login", "/accounts/login/"),
    ("register", "/accounts/register/"), ("reset", "/accounts/password-reset/"),
]:
    check(name, url)

def make(username, role, status="approved", superuser=False):
    user, _ = User.objects.get_or_create(
        username=f"_qa_{username}",
        defaults={"role": role, "landlord_status": status, "is_active": True},
    )
    user.is_superuser = superuser
    user.is_staff = superuser
    user.is_active = True
    user.set_password("qa-pass-123")
    user.save()
    return user

student = make("stud", "student")
landlord = make("land", "landlord")
admin = make("adm", "admin", superuser=True)

hostel = Hostel.objects.filter(verification_status="approved", is_published=True).select_related("landlord").first()
room = Room.objects.filter(hostel=hostel).first() if hostel else None

login_url_ok = True

# student pages
check("student-dash", "/accounts/dashboard/", student)
check("notifications", "/accounts/notifications/", student)
check("msg-inbox", "/messages/", student)
check("msg-new-student", "/messages/new/student/", student)
check("msg-new-landlord", "/messages/new/landlord/", student)
check("msg-new-admin", "/messages/new/admin/", student)
check("msg-group-form", "/messages/groups/new/", student)
if hostel:
    check("hostel-detail", f"/hostels/{hostel.pk}/", student)
if room:
    check("booking-create", f"/bookings/create/{room.pk}/", student)
    check("payment-initiate", f"/payments/initiate/1/", student)

# landlord pages
check("landlord-dash", "/accounts/dashboard/", landlord)
check("manage-hostels", "/manage/hostels/", landlord)
check("create-hostel", "/manage/hostels/add/", landlord)
check("msg-inbox", "/messages/", landlord)

# admin pages
check("admin-dash", "/administration/dashboard/", admin)
for path, name in [
    ("/administration/students/", "students"), ("/administration/landlords/", "landlords"),
    ("/administration/landlords/?status=pending", "landlords-pending"),
    ("/administration/hostels/", "hostels"), ("/administration/hostels/?status=pending", "hostels-pending"),
    ("/administration/bookings/", "bookings"), ("/administration/bookings/?status=confirmed", "bookings-confirmed"),
    ("/administration/financials/?view=payments", "fin-payments"),
    ("/administration/financials/?view=commissions", "fin-commissions"),
    ("/administration/financials/?view=balances", "fin-balances"),
    ("/administration/financials/?view=withdrawals", "fin-withdrawals"),
    ("/administration/disputes/", "disputes"), ("/administration/reports/", "reports"),
    ("/messages/", "msg-inbox"),
]:
    check(name, path, admin)

if hostel:
    check("admin-hostel-detail", f"/administration/hostels/{hostel.pk}/review/", admin)

print("\nRESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAILURES")
for f in FAILS:
    print(" -", f)
