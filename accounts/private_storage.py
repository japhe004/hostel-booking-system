from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateFileStorage(FileSystemStorage):
    def __init__(self, location=None, base_url=None):
        super().__init__(
            location=location or settings.PRIVATE_MEDIA_ROOT,
            base_url=base_url,
        )

    def deconstruct(self):
        return ("accounts.private_storage.PrivateFileStorage", (), {})
