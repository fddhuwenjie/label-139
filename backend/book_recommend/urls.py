"""URL Configuration"""
from django.contrib import admin
from django.urls import path, include

from recommender.views import home_view

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('', home_view, name='home'),
    path('users/', include('users.urls')),
    path('books/', include('books.urls')),
    path('recommend/', include('recommender.urls')),
    path('admin-panel/', include('recommender.admin_urls')),
]
