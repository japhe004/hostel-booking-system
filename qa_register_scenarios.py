"""Test every registration scenario over real HTTP to find the failing one."""
import re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import requests

BASE = "http://127.0.0.1:8000"

def attempt(label, data, files=None):
    s = requests.Session()
    r = s.get(f"{BASE}/accounts/register/")
    m = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r.text)
    token = m.group(1) if m else ""
    data = {**data, "csrfmiddlewaretoken": token}
    r2 = s.post(
        f"{BASE}/accounts/register/", data=data, files=files,
        headers={"Referer": f"{BASE}/accounts/register/"}, allow_redirects=False,
    )
    ok = r2.status_code in (200, 302)
    detail = r2.headers.get("Location", "")
    if r2.status_code == 200:
        # form errors are re-rendered inline
        errs = re.findall(r'<ul class="errorlist"[^>]*>(.*?)</ul>', r2.text, re.S)
        flat = [re.sub(r"<[^>]+>", "", e).strip() for e in errs]
        detail = "; ".join(flat) if flat else "(re-rendered, no visible errorlist)"
    print(f"{'OK  ' if ok else 'BAD '} {label}: {r2.status_code} {detail[:200]}")

common = dict(
    password1="TestingPass123!", password2="TestingPass123!",
    first_name="Test", last_name="User",
)

attempt("student, no email", {**common, "username": "scen_student_noemail", "role": "student"})
attempt("student, with email", {**common, "username": "scen_student_email", "role": "student", "email": "scen@example.test"})
attempt("landlord, full application", {
    **common, "username": "scen_landlord_full", "role": "landlord",
    "national_id": "12345678", "hostel_name": "QA Hostel", "county": "Nairobi",
    "location": "Town", "ownership_information": "Own title deed",
}, files={
    "identity_document": ("id.pdf", b"%PDF-1.4 test", "application/pdf"),
    "ownership_document": ("own.pdf", b"%PDF-1.4 test", "application/pdf"),
})
attempt("landlord, missing documents", {
    **common, "username": "scen_landlord_nodocs", "role": "landlord",
    "national_id": "12345678", "hostel_name": "QA Hostel", "county": "Nairobi",
    "location": "Town", "ownership_information": "Own title deed",
})
attempt("duplicate username", {**common, "username": "scen_student_email", "role": "student"})
attempt("weak password", {**common, "username": "scen_weakpw", "role": "student", "password1": "123", "password2": "123"})
attempt("empty everything", {})
