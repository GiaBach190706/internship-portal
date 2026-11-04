from django.urls import path

from applications.views import (
    apply_to_job,
    download_application_resume,
    employer_application_detail,
    employer_job_applications,
)

from . import views

app_name = 'jobs'

urlpatterns = [
    path('', views.job_list, name='job_list'),
    path('suggestions/', views.search_suggestions, name='search_suggestions'),
    path('saved/', views.saved_jobs, name='saved_jobs'),
    path('<int:pk>/save/', views.toggle_saved_job, name='toggle_saved_job'),
    path('manage/', views.employer_dashboard, name='employer_dashboard'),
    path(
        'manage/<int:pk>/visibility/',
        views.toggle_job_visibility,
        name='toggle_job_visibility',
    ),
    path('manage/add/', views.job_create, name='job_create'),
    path(
        'manage/applications/<int:pk>/resume/',
        download_application_resume,
        name='application_resume',
    ),
    path(
        'manage/applications/<int:pk>/',
        employer_application_detail,
        name='employer_application_detail',
    ),
    path(
        'manage/<int:job_id>/applications/',
        employer_job_applications,
        name='employer_job_applications',
    ),
    path('manage/<int:pk>/edit/', views.job_update, name='job_update'),
    path('manage/<int:pk>/delete/', views.job_delete, name='job_delete'),
    path('<int:pk>/apply/', apply_to_job, name='apply'),
    path('<int:pk>/', views.job_detail, name='job_detail'),
]
