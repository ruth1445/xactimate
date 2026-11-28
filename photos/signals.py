from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from .models import ProjectPhoto
from .storage import private_storage

@receiver(post_delete, sender=ProjectPhoto)
def remove_files(sender, instance, using, **kwargs):
    """Delete files only after the database transaction commits."""
    names = (instance.image, instance.thumbnail)
    def cleanup():
        for name in names:
            if name:
                try:
                    private_storage.delete(name)
                except OSError:
                    pass
    transaction.on_commit(cleanup, using=using)
