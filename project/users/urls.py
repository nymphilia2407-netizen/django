from django.urls import path
from . import views

urlpatterns_auth = [
    path('register/', views.register, name='register'),     # POST /api/auth/register/
    path('login/', views.login, name='login'),              # POST /api/auth/login/
    path('logout/', views.logout, name='logout'),           # POST /api/auth/logout/
]

urlpatterns_users = [
    path('me/', views.user_profile, name='user_profile'),   # GET, PUT, DELETE /api/users/me/
    path('search/', views.search_users, name='search_users'), # GET /api/users/search/
]