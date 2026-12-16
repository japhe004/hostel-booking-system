"""Reproduce the account-creation bug reported by the user."""
import os, sys, django
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

from django.test import Client
from accounts.models import User

User.objects.filter(username="bugtest1").delete()
c = Client()
r = c.post("/accounts/register/", {
    "username": "bugtest1",
    "password1": "TestingPass123!",
    "password2": "TestingPass123!",
    "role": "student",
    "email": "bugtest1@example.test",
})
print("status:", r.status_code)
print("redirect:", r.get("location", "none"))
u = User.objects.filter(username="bugtest1").first()
print("user created:", bool(u))
if not u and r.status_code == 500:
    # show the traceback embedded in the 500 page
    import re
    body = r.content.decode("utf-8", "replace")
    m = re.search(r"<pre.*?>(.*?)</pre>", body, re.S)
    if m:
        import html as h
        print(h.unescape(m.group(1))[:1500])
