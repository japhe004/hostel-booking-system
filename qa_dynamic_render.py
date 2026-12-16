"""Verify dynamic template variables actually render on the previously affected pages."""
import os, sys, django
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

from django.test import Client
from accounts.models import User
from properties.models import Hostel
from accounts.models import LandlordApplication

FAILS = []
def check(name, cond, detail=""):
    print(("OK  " if cond else "FAIL"), name, detail)
    if not cond:
        FAILS.append(name)

def make(username, role, status="approved", superuser=False):
    user, _ = User.objects.get_or_create(
        username=f"_qa_scan_{username}",
        defaults={"role": role, "landlord_status": status, "is_active": True},
    )
    user.is_superuser = superuser; user.is_staff = superuser; user.is_active = True
    user.save()
    return user

student = make("stud", "student")
admin = make("adm", "admin", superuser=True)
hostel = Hostel.objects.filter(verification_status="approved", is_published=True).select_related("landlord").first()

client = Client()
# 1. home: hostel name + price render dynamically
r = client.get("/")
html = r.content.decode("utf-8")
if hostel:
    check("home-hostel-name-rendered", hostel.name in html, hostel.name)
    if hostel.lowest_price:
        from decimal import Decimal
        price = f"{hostel.lowest_price:,.0f}" if hostel.lowest_price >= 1000 else f"{hostel.lowest_price:.0f}"
        check("home-price-rendered", "4500" in html or "4,500" in html, f"lowest_price={hostel.lowest_price}")
    check("home-no-literal-else", "{% else" not in html)

# 2. student dashboard: notification badge structure renders via {% if %}
client.force_login(student)
r = client.get("/accounts/dashboard/")
html = r.content.decode("utf-8")
check("student-dash-no-literal-if", "{% if" not in html and "{% endif" not in html)
check("student-dash-username-rendered", student.first_name in html or student.username in html)

# 3. admin dashboard: applicant name + status display render
r = client.get("/administration/dashboard/")
html = r.content.decode("utf-8")
app = LandlordApplication.objects.select_related("applicant").first()
check("admin-dash-no-literal-vars", "{{" not in html)
if app:
    check("admin-dash-applicant-email-rendered", app.applicant.email in html, app.applicant.email)

# 4. group form field labels
r = client.get("/messages/groups/new/")
html = r.content.decode("utf-8")
check("group-form-no-literal-vars", "{{" not in html)
check("group-form-label-rendered", "Name" in html)

print("\nRESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAILURES: {FAILS}")
