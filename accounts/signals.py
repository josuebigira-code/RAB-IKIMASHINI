from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Customer, MachineryOwner, User, UserProfile


@receiver(post_save, sender=User)
def ensure_user_related_records(sender, instance, created, **kwargs):
    """Create the profile and role record when a user is created.

    This also covers users created from the Django admin or shell.
    """
    if not created:
        return
    UserProfile.objects.get_or_create(
        user=instance,
        defaults={
            "full_name": instance.get_full_name() or instance.username,
            "phone": instance.phone,
        },
    )
    if instance.is_owner():
        MachineryOwner.objects.get_or_create(user=instance)
    elif instance.is_customer():
        Customer.objects.get_or_create(user=instance)
