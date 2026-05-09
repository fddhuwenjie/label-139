from django.urls import path
from . import admin_views

app_name = 'admin_panel'

urlpatterns = [
    path('', admin_views.admin_dashboard, name='dashboard'),
    path('users/', admin_views.admin_users, name='users'),
    path('users/add/', admin_views.admin_user_edit, name='user_add'),
    path('users/<int:user_id>/edit/', admin_views.admin_user_edit, name='user_edit'),
    path('users/<int:user_id>/delete/', admin_views.admin_user_delete, name='user_delete'),
    path('books/', admin_views.admin_books, name='books'),
    path('books/add/', admin_views.admin_book_edit, name='book_add'),
    path('books/<int:book_id>/edit/', admin_views.admin_book_edit, name='book_edit'),
    path('books/<int:book_id>/delete/', admin_views.admin_book_delete, name='book_delete'),
    path('logs/', admin_views.admin_logs, name='logs'),
    path('algorithm/', admin_views.admin_run_algorithm, name='run_algorithm'),
    path('evaluation/', admin_views.admin_evaluation, name='evaluation'),
]
