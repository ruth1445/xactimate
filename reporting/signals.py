from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from photos.storage import private_storage
from .models import CompanyProfile

def delete_after_commit(name, using=None):
    """Remove a private file once the surrounding transaction has committed."""
    if not name:
        return
    def cleanup():
        try:
            private_storage.delete(name)
        except OSError:
            pass
    transaction.on_commit(cleanup, using=using)

@receiver(post_delete, sender=CompanyProfile)
def remove_logo(sender, instance, using, **kwargs):
    delete_after_commit(instance.logo, using)
