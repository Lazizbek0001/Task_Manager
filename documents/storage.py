"""Private storage for document files: never served by /media/, only through
a permission-checked download view. The location is read from settings on
every access so tests can point it at a temporary directory."""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(base_url=None)

    @property
    def base_location(self):
        return settings.EDO_PRIVATE_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Private document files have no public URL; use the download view.")


private_storage = PrivateStorage()
