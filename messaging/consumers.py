from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from .models import Conversation, ConversationMember
from .views import _clean_message_content, _create_message, _message_payload


class MessageConsumer(AsyncJsonWebsocketConsumer):
    """Realtime conversation channel. Persists via the same code path as HTTP."""

    async def connect(self):
        self.conversation_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        if not await self.is_participant():
            await self.close()
            return
        self.room_group = f"conversation_{self.conversation_id}"
        await self.channel_layer.group_add(self.room_group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if hasattr(self, "room_group"):
            await self.channel_layer.group_discard(self.room_group, self.channel_name)

    async def receive_json(self, content):
        if not await self.is_participant():
            await self.close()
            return
        try:
            text = _clean_message_content(content.get("content", ""))
        except Exception as error:
            await self.send_json({"error": str(getattr(error, "message", error))})
            return
        raw_client_id = (content.get("client_message_id") or "").strip()
        message = await self.persist_message(text, raw_client_id or None)
        await self.channel_layer.group_send(
            self.room_group,
            {"type": "chat.message", **message},
        )

    async def chat_message(self, event):
        # Only echo to members (membership is re-checked; cheap query).
        if not await self.is_participant():
            await self.close()
            return
        await self.send_json({
            "type": "message",
            "id": event["id"],
            "content": event["content"],
            "sender_id": event["sender_id"],
            "sender_name": event["sender_name"],
            "created_at": event["created_at"],
            "client_message_id": event.get("client_message_id"),
        })

    @database_sync_to_async
    def is_participant(self):
        user = self.scope["user"]
        if isinstance(user, AnonymousUser) or not user.is_authenticated:
            return False
        if not user.is_active or user.is_suspended:
            return False
        return Conversation.objects.filter(
            pk=self.conversation_id,
            members__user=user,
            members__is_active=True,
        ).exists()

    @database_sync_to_async
    def persist_message(self, text, client_message_id):
        conversation = Conversation.objects.get(pk=self.conversation_id)
        if client_message_id:
            from uuid import UUID
            try:
                existing = Message.objects.filter(
                    conversation=conversation,
                    sender=self.scope["user"],
                    client_message_id=UUID(client_message_id),
                ).first()
            except ValueError:
                existing = None
            if existing:
                return _message_payload(existing)
        message = _create_message(conversation, self.scope["user"], text, client_message_id)
        return _message_payload(message)
