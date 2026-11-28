import uuid
from django.db import models
from estimates.models import Project
from .storage import private_storage

MAX_PHOTOS_PER_PROJECT = 60

def _path(project_id, suffix):
    return f"photos/{project_id}/{uuid.uuid4().hex}{suffix}"

class ProjectPhoto(models.Model):
    project = models.ForeignKey(Project, related_name="photos", on_delete=models.CASCADE)
    image = models.CharField(max_length=255, help_text="Name inside private storage.")
    thumbnail = models.CharField(max_length=255)
    original_name = models.CharField(max_length=120, blank=True)
    content_type = models.CharField(max_length=20)
    size = models.PositiveIntegerField(default=0)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    caption = models.CharField(max_length=200, blank=True)
    room = models.CharField(max_length=80, blank=True)
    notes = models.TextField(blank=True, max_length=2000)
    include_in_report = models.BooleanField(default=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["room", "uploaded_at", "pk"]

    def __str__(self):
        return self.caption or self.original_name or f"Photo {self.pk}"

    @property
    def extension(self):
        return "png" if self.content_type == "image/png" else "jpg"

    @classmethod
    def create_from(cls, project, processed, original_name, **fields):
        """Write files to private storage then create the row."""
        image = private_storage.save(_path(project.pk, "." + processed.ext), _Bytes(processed.data))
        try:
            thumb = private_storage.save(_path(project.pk, "_thumb.jpg"), _Bytes(processed.thumb))
        except Exception:
            private_storage.delete(image)
            raise
        try:
            return cls.objects.create(project=project, image=image, thumbnail=thumb, original_name=original_name[:120],
                content_type=processed.content_type, size=len(processed.data), width=processed.width,
                height=processed.height, **fields)
        except Exception:
            private_storage.delete(image)
            private_storage.delete(thumb)
            raise

    def open_image(self):
        return private_storage.open(self.image, "rb")

    def open_thumbnail(self):
        return private_storage.open(self.thumbnail, "rb")

def _Bytes(data):
    from django.core.files.base import ContentFile
    return ContentFile(data)
