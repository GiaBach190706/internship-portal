from django.urls import path

from . import views

app_name = 'notifications'

urlpatterns = [
    path('', views.notification_list, name='list'),
    path('<int:pk>/', views.open_notification, name='open'),
    path('read-all/', views.mark_all_read, name='mark_all_read'),
    path('email/', views.email_preference, name='email_preference'),
]
