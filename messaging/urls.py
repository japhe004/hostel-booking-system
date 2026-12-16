from django.urls import path
from . import views

app_name = "messaging"

urlpatterns = [
    path("", views.inbox, name="inbox"),
    path("new/<str:role>/", views.new_private_conversation, name="new_private"),
    path("groups/new/", views.create_group, name="create_group"),
    path("groups/institution/", views.create_institution_group, name="create_institution_group"),
    path("groups/<int:pk>/members/<str:action>/", views.manage_group_members, name="manage_group_members"),
    path("groups/<int:pk>/leave/", views.leave_group, name="leave_group"),
    path("contact/hostel/<int:hostel_id>/", views.contact_landlord, name="contact_landlord"),
    path("contact/administrators/", views.contact_administrators, name="contact_administrators"),
    path("contact/landlord/<int:landlord_id>/", views.contact_landlord_as_admin, name="contact_landlord_as_admin"),
    path("<int:pk>/messages/", views.conversation_messages, name="messages_api"),
    path("<int:pk>/send/", views.send_message, name="send_message"),
    path("<int:pk>/", views.conversation_detail, name="detail"),
]
