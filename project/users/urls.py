from django.urls import path
from . import views

urlpatterns_auth = [
    path('register/', views.register, name='register'),
    path('login/', views.login, name='login'),
    path('logout/', views.logout, name='logout'),
]

urlpatterns_users = [
    path('me/', views.user_profile, name='user_profile'),
    path('search/', views.search_users, name='search_users'),
]