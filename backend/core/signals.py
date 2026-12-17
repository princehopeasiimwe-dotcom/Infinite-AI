from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile, Subscription


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_records(sender, instance, created, **kwargs):
    """Every user (including ones made by `createsuperuser`) gets a profile and a free subscription."""
    if created:
        Profile.objects.get_or_create(user=instance)
        Subscription.objects.get_or_create(user=instance)