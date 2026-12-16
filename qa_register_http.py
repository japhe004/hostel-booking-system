"""Register a user over real HTTP against the live dev server and print the result."""
import re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import requests

BASE = "http://127.0.0.1:8000"
s = requests.Session()
r = s.get(f"{BASE}/accounts/register/")
print("GET status:", r.status_code)
m = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', r.text)
if not m:
    print("NO CSRF TOKEN FOUND — page may be an error page")
    print(r.text[:600])
    sys.exit(1)
token = m.group(1)
r2 = s.post(
    f"{BASE}/accounts/register/",
    data={
        "username": "httpuser3",
        "password1": "TestingPass123!",
        "password2": "TestingPass123!",
        "role": "student",
        "email": "h3@example.test",
        "csrfmiddlewaretoken": token,
    },
    headers={"Referer": f"{BASE}/accounts/register/"},
    allow_redirects=False,
)
print("POST status:", r2.status_code, "->", r2.headers.get("Location", "(no redirect)"))
if r2.status_code >= 500:
    print(r2.text[:1200])
