from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import TourProgress
from .tour_config import TOUR_VERSION


@receiver(post_save, sender=get_user_model())
def create_initial_tour(sender, instance, created, **kwargs):
    if created:
        TourProgress.objects.get_or_create(
            user=instance,
            defaults={'tour_version': TOUR_VERSION},
        )
