"""QA: full messaging flow end-to-end against the real DB (no test runner needed)."""
import os, sys, django
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()
from django.conf import settings
settings.ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
settings.MESSAGING_ENABLED = True

from django.test import Client
from django.urls import reverse
from accounts.models import User
from messaging.models import Conversation, ConversationMember, Message, MessageReceipt

FAILS = []
def check(name, cond, detail=""):
    print(("OK  " if cond else "FAIL"), name, detail)
    if not cond:
        FAILS.append(name)

def mk(u, r, **kw):
    user, _ = User.objects.get_or_create(username=u, defaults={"role": r, **kw})
    user.role = r; user.is_active = True
    for k, v in kw.items():
        setattr(user, k, v)
    user.save()
    return user

student = mk("mqa_student", User.Role.STUDENT)
student2 = mk("mqa_student2", User.Role.STUDENT)
landlord = mk("mqa_landlord", User.Role.LANDLORD, landlord_status=User.LandlordStatus.APPROVED)
admin = mk("mqa_admin", User.Role.ADMIN, is_superuser=True, is_staff=True)

# private student->landlord
c = Client(); c.force_login(student)
r = c.post(reverse("messaging:new_private", args=["landlord"]), {"recipient_id": landlord.pk})
check("create-private", r.status_code == 302)
conv = Conversation.objects.filter(conversation_type="private", members__user=student).latest("pk")
check("two-participants", set(conv.participants.values_list("pk", flat=True)) == {student.pk, landlord.pk})

# duplicate prevention
before = Conversation.objects.count()
r = c.post(reverse("messaging:new_private", args=["landlord"]), {"recipient_id": landlord.pk})
check("no-duplicate", Conversation.objects.count() == before, f"{before}->{Conversation.objects.count()}")

# send message via no-JS POST
r = c.post(reverse("messaging:detail", args=[conv.pk]), {"content": "Hi landlord!"})
check("send-nojs", r.status_code == 302)
check("message-stored", conv.messages.filter(content="Hi landlord!").exists())

# send via AJAX endpoint
r = c.post(reverse("messaging:send_message", args=[conv.pk]), {"content": "Ajax hello"},
           headers={"X-Requested-With": "XMLHttpRequest"})
check("send-ajax", r.status_code == 201, str(r.status_code))
data = r.json()
check("ajax-payload", data["content"] == "Ajax hello" and data["sender_id"] == student.pk)

# validation
r = c.post(reverse("messaging:send_message", args=[conv.pk]), {"content": "   "},
           headers={"X-Requested-With": "XMLHttpRequest"})
check("empty-rejected", r.status_code == 400)
r = c.post(reverse("messaging:send_message", args=[conv.pk]), {"content": "x" * 5000},
           headers={"X-Requested-With": "XMLHttpRequest"})
check("toolong-rejected", r.status_code == 400)

# history persists + receipt read
c2 = Client(); c2.force_login(landlord)
r = c2.get(reverse("messaging:detail", args=[conv.pk]))
check("history-visible", "Hi landlord!" in r.content.decode() and "Ajax hello" in r.content.decode())
receipts = MessageReceipt.objects.filter(recipient=landlord, message__conversation=conv, read_at__isnull=True)
check("receipts-marked-read", receipts.count() == 0)

# polling API
r = c2.get(reverse("messaging:messages_api", args=[conv.pk]))
check("polling-api", r.status_code == 200 and len(r.json()["messages"]) >= 2)

# security: stranger can't view/send/poll
c3 = Client(); c3.force_login(student2)
check("stranger-view-404", c3.get(reverse("messaging:detail", args=[conv.pk])).status_code == 404)
check("stranger-send-404", c3.post(reverse("messaging:send_message", args=[conv.pk]), {"content": "hi"}).status_code == 404)
check("stranger-poll-404", c3.get(reverse("messaging:messages_api", args=[conv.pk])).status_code == 404)

# anonymous locked out
c4 = Client()
check("anon-inbox-redirect", c4.get(reverse("messaging:inbox")).status_code in (302, 401))
check("anon-send-redirect", c4.post(reverse("messaging:send_message", args=[conv.pk]), {"content": "hi"}).status_code in (302, 401))

# group flow
r = c.post(reverse("messaging:create_group"), {
    "name": "QA Group", "description": "test",
    "participants": [landlord.pk, admin.pk],
})
check("create-group", r.status_code == 302)
group = Conversation.objects.filter(name="QA Group").latest("pk")
check("group-members", group.members.filter(is_active=True).count() == 3)
check("creator-admin", group.members.get(user=student).role == "admin")
r = c.post(reverse("messaging:send_message", args=[group.pk]), {"content": "group msg"},
           headers={"X-Requested-With": "XMLHttpRequest"})
check("group-send", r.status_code == 201)
# non-member denied
check("nonmember-group-404", c3.get(reverse("messaging:detail", args=[group.pk])).status_code == 404)
# remove member (admin-only action by creator)
r = c.post(reverse("messaging:manage_group_members", args=[group.pk, "remove"]), {"user_id": landlord.pk})
check("remove-member", r.status_code == 302 and not group.members.get(user=landlord).is_active)
# removed member loses access
check("removed-loses-access", c2.get(reverse("messaging:detail", args=[group.pk])).status_code == 404)
# member cannot manage members
r = c2b = Client(); c2b.force_login(admin)
check("member-cannot-manage", c2b.post(reverse("messaging:manage_group_members", args=[group.pk, "add"]), {"user_ids": [landlord.pk]}).status_code == 302)

# unread count in inbox
c5 = Client(); c5.force_login(landlord)
r = c5.get(reverse("messaging:inbox"))
html = r.content.decode()
check("inbox-renders", r.status_code == 200)
check("inbox-preview-text", "Ajax hello" in html)
check("no-literal-templates", "{{" not in html and "{%" not in html)

print("\nRESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAILURES: {FAILS}")
