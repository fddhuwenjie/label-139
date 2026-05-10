from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Rating


@receiver(post_save, sender=Rating)
def invalidate_cache_on_rating_save(sender, instance, **kwargs):
    from recommender.algorithms import invalidate_recommender_cache
    invalidate_recommender_cache()
