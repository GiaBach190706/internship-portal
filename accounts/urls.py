from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', views.RoleLoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('verify-email/sent/', views.verification_sent, name='verification_sent'),
    path('verify-email/resend/', views.resend_verification, name='resend_verification'),
    path('verify-email/<str:token>/', views.verify_email, name='verify_email'),
    path('password/reset/', views.PortalPasswordResetView.as_view(), name='password_reset'),
    path(
        'password/reset/sent/',
        TemplateView.as_view(template_name='accounts/password_reset_done.html'),
        name='password_reset_done',
    ),
    path(
        'password/reset/<uidb64>/<token>/',
        views.PortalPasswordResetConfirmView.as_view(),
        name='password_reset_confirm',
    ),
    path('password/change/', views.PortalPasswordChangeView.as_view(), name='password_change'),
    path('profile/', views.student_profile, name='student_profile'),
    path('profile/cv/', views.cv_review, name='cv_review'),
    path('profile/cv/file/', views.my_resume, name='my_resume'),
    path('profile/cv/analyze/', views.cv_analyze, name='cv_analyze'),
    path('profile/skills/<int:skill_id>/add/', views.add_profile_skill, name='add_profile_skill'),
    path('onboarding/', views.onboarding, name='onboarding'),
    path('onboarding/<int:step>/', views.onboarding, name='onboarding_step'),
]
