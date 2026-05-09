from django.urls import path
from . import views

app_name = 'books'

urlpatterns = [
    path('', views.book_list_view, name='list'),
    path('<int:book_id>/', views.book_detail_view, name='detail'),
    path('<int:book_id>/rate/', views.rate_book_view, name='rate'),
]
