"""Private file storage. Files live outside static/media dirs and are never URL-addressable."""
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible
from django.utils.functional import cached_property

@deconstructible
class PrivateStorage(FileSystemStorage):
    """Reads PRIVATE_FILES_ROOT lazily (so tests can override it) and exposes no URL."""

    @cached_property
    def base_location(self):
        return str(settings.PRIVATE_FILES_ROOT)

    @cached_property
    def location(self):
        import os
        return os.path.abspath(self.base_location)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.directory_permissions_mode = 0o700
        self.file_permissions_mode = 0o600

    def url(self, name):
        raise ValueError("Private files have no public URL; use the authenticated download views.")

    def _clear_cached_properties(self, setting, **kwargs):
        super()._clear_cached_properties(setting, **kwargs)
        if setting == "PRIVATE_FILES_ROOT":
            self.__dict__.pop("base_location", None)
            self.__dict__.pop("location", None)

private_storage = PrivateStorage()
