import os, django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hostel_project.settings")
django.setup()

from django.template.loader import get_template
TEMPLATES = [
    "base.html", "home.html",
    "properties/list.html", "properties/detail.html", "properties/manage.html", "properties/form.html",
    "accounts/login.html", "accounts/register.html", "accounts/logged_out.html", "accounts/password_reset.html",
    "accounts/landlord_application.html", "accounts/notifications.html",
    "dashboards/student.html", "dashboards/landlord.html", "dashboards/landlord_pending.html", "dashboards/admin.html",
    "bookings/create.html", "payments/initiate.html",
    "messaging/inbox.html", "messaging/detail.html", "messaging/new_private.html", "messaging/group_form.html",
    "messaging/institution_group_form.html", "messaging/conversation_row.html",
    "administration/students.html", "administration/landlords.html", "administration/hostels.html",
    "administration/bookings.html", "administration/financials.html", "administration/reports.html",
    "administration/disputes.html", "administration/landlord_detail.html", "administration/hostel_detail.html",
    "administration/includes/pagination.html",
]
for path in TEMPLATES:
    try:
        get_template(path)
        print("OK  ", path)
    except Exception as e:
        print("FAIL", path, "->", type(e).__name__, str(e)[:140])
