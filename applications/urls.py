from django.urls import path

from . import views

app_name = 'applications'

urlpatterns = [
    path('', views.my_applications, name='my_applications'),
    path('<int:pk>/withdraw/', views.withdraw_application, name='withdraw'),
]
