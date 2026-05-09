from django.contrib import admin
from .models import Category, Book, Rating, BrowseHistory, SystemLog

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'created_at')

@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'author', 'category', 'avg_rating', 'rating_count')
    list_filter = ('category',)
    search_fields = ('title', 'author')

@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'book', 'score', 'created_at')

@admin.register(BrowseHistory)
class BrowseHistoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'book', 'created_at')

@admin.register(SystemLog)
class SystemLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'log_type', 'message', 'created_at')
    list_filter = ('log_type',)
