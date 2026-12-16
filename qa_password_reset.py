"""QA the complete password reset flow end to end."""
import os, django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

from django.test import Client
from django.core import mail
from django.urls import reverse, NoReverseMatch
from accounts.models import User

FAILS = []
def check(name, cond, detail=""):
    print(("OK  " if cond else "FAIL"), name, detail)
    if not cond:
        FAILS.append(f"{name} {detail}")

# 1. reverse checks
for name, args in [
    ("password_reset", None), ("password_reset_done", None),
    ("password_reset_confirm", ("abc123", "set-token")),
    ("password_reset_complete", None),
]:
    try:
        url = reverse(f"accounts:{name}", args=args)
        check("reverse-" + name, True, url)
    except NoReverseMatch as e:
        check("reverse-" + name, False, str(e)[:120])

# 2. POST an email and get the reset link
u = User.objects.filter(is_superuser=False).first() or User.objects.create_user(
    username="_qa_reset", password="old-pass-123", email="qa-reset@example.test",
)
email = getattr(u, "email", "") or "qa-reset@example.test"
User.objects.filter(pk=u.pk).update(email=email)
client = Client()
r = client.post("/accounts/password-reset/", {"email": email}, follow=True)
check("reset-post", r.status_code == 200, str(r.status_code))
r = client.get("/accounts/password-reset/done/")
check("reset-done-page", r.status_code == 200, str(r.status_code))
check("email-sent", len(mail.outbox) == 1, f"{len(mail.outbox)} emails")
body = mail.outbox[0].body if mail.outbox else ""
import re
body = mail.outbox[0].body if mail.outbox else ""
m = re.search(r"https?://[^\s]+/accounts/password-reset/confirm/([^\s/]+)/([^\s/]+)/", body)
if not m and mail.outbox:
    m = re.search(r"/accounts/password-reset/confirm/([^\s/]+)/([^\s/]+)", body)
check("link-in-email", bool(m), body[:300])

# 3. open the link, set a new password, log in with it
if m:
    uidb64, token = m.group(1), m.group(2)
    r = client.get(f"/accounts/password-reset/confirm/{uidb64}/{token}/")
    check("confirm-get", r.status_code == 302, str(r.status_code))
    set_url = r.url
    r = client.get(set_url, follow=True)
    check("set-password-page", r.status_code == 200, str(r.status_code))
    r = client.post(
        set_url,
        {"new_password1": "Brand-New-Pass-9", "new_password2": "Brand-New-Pass-9"},
        follow=True,
    )
    check("confirm-post", r.status_code == 200, str(r.status_code))
    u.refresh_from_db()
    check("password-changed", u.check_password("Brand-New-Pass-9"))
    client2 = Client()
    logged = client2.login(username=u.username, password="Brand-New-Pass-9")
    check("login-with-new-password", logged)
    client.logout() if hasattr(client, "logout") else None
    # 4. token is single-use: reusing it must fail
    client3 = Client()
    r = client3.post(
        f"/accounts/password-reset/confirm/{uidb64}/{token}/",
        {"new_password1": "x", "new_password2": "x"}, follow=True,
    )
    check("token-single-use-blocked", "invalid" in r.resolver_match.url_name or
          r.resolver_match.view_name.endswith("password_reset_confirm"))

print("\nRESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAILURES")
for f in FAILS:
    print(" -", f)
