from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .forms import StudentProfileForm
from .models import StudentProfile, User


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
    list_display = ('full_name', 'user', 'school', 'field_of_study', 'interested_category')
    list_filter = ('interested_category', 'school')
    search_fields = ('full_name', 'school', 'field_of_study', 'user__username')
