from django.db.models.signals import post_delete
from django.dispatch import receiver
from .models import ProjectPhoto
from .storage import private_storage

@receiver(post_delete, sender=ProjectPhoto)
def remove_files(sender, instance, **kwargs):
    """Runs for direct deletes and project cascades alike."""
    for name in (instance.image, instance.thumbnail):
        if name:
            try:
                private_storage.delete(name)
            except OSError:
                pass
