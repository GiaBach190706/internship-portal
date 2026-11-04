from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', views.RoleLoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.student_profile, name='student_profile'),
    path('onboarding/', views.onboarding, name='onboarding'),
    path('onboarding/<int:step>/', views.onboarding, name='onboarding_step'),
]
