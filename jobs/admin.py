from django.contrib import admin

from .models import Category, Company, Job, SavedJob, Skill


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('name', 'group')
    list_editable = ('group',)
    list_filter = ('group',)
    search_fields = ('name',)


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'employer', 'location', 'company_size')
    list_filter = ('company_size', 'industries')
    filter_horizontal = ('industries',)
    search_fields = ('name', 'location', 'address', 'employer__username')


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'company',
        'category',
        'job_type',
        'work_mode',
        'salary_display',
        'location',
        'deadline',
        'is_active',
        'created_at',
    )
    list_filter = ('category', 'job_type', 'work_mode', 'location', 'deadline', 'is_active')
    search_fields = ('title', 'company__name', 'location', 'category__name', 'skills__name')


@admin.register(SavedJob)
class SavedJobAdmin(admin.ModelAdmin):
    list_display = ('student', 'job', 'created_at')
    search_fields = ('student__username', 'job__title')
    raw_id_fields = ('student', 'job')
