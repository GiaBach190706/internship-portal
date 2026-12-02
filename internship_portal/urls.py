"""
URL configuration for internship_portal project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from jobs import stats_views
from jobs import views as job_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('company/edit/', job_views.company_edit, name='company_edit'),
    path('companies/<int:pk>/', job_views.company_detail, name='company_detail'),
    path('thong-ke/', stats_views.market_stats, name='market_stats'),
    path('thong-ke/xuat-csv/', stats_views.market_stats_csv, name='market_stats_csv'),
    path('', include('accounts.urls')),
    path('jobs/', include('jobs.urls')),
    path('applications/', include('applications.urls')),
    path('notifications/', include('notifications.urls')),
]

# Chỉ logo công ty là công khai; CV trong media/resumes/ luôn đi qua view có kiểm tra quyền.
urlpatterns += static(
    f'{settings.MEDIA_URL}logos/',
    document_root=settings.MEDIA_ROOT / 'logos',
)
