from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', views.RoleLoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.student_profile, name='student_profile'),
    path('profile/cv/', views.cv_review, name='cv_review'),
    path('profile/cv/file/', views.my_resume, name='my_resume'),
    path('profile/cv/analyze/', views.cv_analyze, name='cv_analyze'),
    path('profile/skills/<int:skill_id>/add/', views.add_profile_skill, name='add_profile_skill'),
    path('onboarding/', views.onboarding, name='onboarding'),
    path('onboarding/<int:step>/', views.onboarding, name='onboarding_step'),
]
