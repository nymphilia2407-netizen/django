from django.urls import path
from . import views

urlpatterns = [
    path('auth/register', views.register, name='register'),
    path('auth/login', views.login, name='login'),
    path('auth/logout', views.logout, name='logout'),
    path('users/me', views.user_profile, name='user_profile'),
    path('users/search', views.search_users, name='search_users'),
]