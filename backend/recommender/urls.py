from django.urls import path
from . import views

app_name = 'recommender'

urlpatterns = [
    path('compare/', views.recommend_compare_view, name='compare'),
]
