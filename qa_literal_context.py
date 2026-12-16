"""Show the raw HTML around each literal hit to determine if output is genuinely broken."""
import os, re, django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

from django.test import Client
from accounts.models import User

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
admin = make("adm", "admin", superuser=True)

import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def dump(who, path, patterns):
    client.force_login({"admin": admin}.get(who, student))
    r = client.get(path, follow=True)
    html = r.content.decode(r.charset or "utf-8", "replace")
    print("=" * 70)
    print(who, path)
    for pat in patterns:
        for m in re.finditer(pat, html):
            s = max(0, m.start() - 120)
            print("--- context around literal:")
            print(html[s:m.end() + 120].replace("\n", "\\n"))
    client.logout()

dump("anon", "/", [r"\{%[^%]*%\}"])
dump("student", "/accounts/dashboard/", [r"\{%[^%]*%\}"])
dump("student", "/messages/groups/new/", [r"\{\{[^}]*\}\}"])
dump("admin", "/administration/dashboard/", [r"\{\{[^}]*\}\}"])
