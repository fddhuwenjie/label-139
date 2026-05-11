from django.db.models.signals import post_save
from django.dispatch import receiver
from books.models import Rating, Book
from recommender.algorithms import invalidate_rating_cache, invalidate_content_cache, invalidate_all_recommender_cache


@receiver(post_save, sender=Rating)
def handle_rating_save(sender, instance, created, **kwargs):
    invalidate_rating_cache()


@receiver(post_save, sender=Book)
def handle_book_save(sender, instance, created, **kwargs):
    invalidate_content_cache()
