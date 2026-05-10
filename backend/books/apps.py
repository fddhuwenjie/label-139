from django.apps import AppConfig
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.core.cache import cache
from pathlib import Path
from django.conf import settings


class BooksConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'books'

    def ready(self):
        from books.models import Rating, Book

        @receiver(post_save, sender=Rating)
        def invalidate_rating_cache(sender, instance, **kwargs):
            cache.delete('rating_matrix_data')
            cache.delete('user_similarity_df')
            cache.delete('item_similarity_df')

        @receiver(post_save, sender=Book)
        def invalidate_content_cache(sender, instance, **kwargs):
            cache.delete('content_similarity_index')
            cache_dir = Path(settings.BASE_DIR) / 'cache_data'
            sim_file = cache_dir / 'content_similarity.joblib'
            if sim_file.exists():
                try:
                    sim_file.unlink()
                except Exception:
                    pass
