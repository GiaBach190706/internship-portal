from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .forms import StudentProfileForm
from .models import CVAnalysis, StudentProfile, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Thông tin vai trò', {'fields': ('role',)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Thông tin vai trò', {'fields': ('role',)}),
    )
    list_display = ('username', 'email', 'role', 'is_staff', 'is_active')
    list_filter = ('role', 'is_staff', 'is_active')


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    form = StudentProfileForm
    list_display = ('full_name', 'user', 'school', 'field_of_study')
    list_filter = ('interested_categories', 'school')
    search_fields = ('full_name', 'school', 'field_of_study', 'user__username')


@admin.register(CVAnalysis)
class CVAnalysisAdmin(admin.ModelAdmin):
    list_display = ('profile', 'resume_name', 'status', 'page_count', 'parser', 'analyzed_at')
    list_filter = ('status', 'parser')
    search_fields = ('profile__full_name', 'profile__user__username')
    readonly_fields = ('analyzed_at',)
