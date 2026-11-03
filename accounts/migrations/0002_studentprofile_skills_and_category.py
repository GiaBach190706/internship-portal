from django.db import migrations, models
import django.db.models.deletion


def migrate_legacy_skills(apps, schema_editor):
    StudentProfile = apps.get_model('accounts', 'StudentProfile')
    Skill = apps.get_model('jobs', 'Skill')

    for profile in StudentProfile.objects.exclude(legacy_skills='').iterator():
        names = profile.legacy_skills.replace(';', ',').replace('\n', ',').split(',')
        for raw_name in names:
            name = raw_name.strip()
            if not name:
                continue
            skill = Skill.objects.filter(name__iexact=name).first()
            if skill is None:
                skill = Skill.objects.create(name=name)
            profile.skills.add(skill)


def restore_legacy_skills(apps, schema_editor):
    StudentProfile = apps.get_model('accounts', 'StudentProfile')

    for profile in StudentProfile.objects.all().iterator():
        profile.legacy_skills = ', '.join(
            profile.skills.values_list('name', flat=True),
        )
        profile.save(update_fields=['legacy_skills'])


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
        ('jobs', '0003_category_skill_job_allowance_job_is_active_and_more'),
    ]

    operations = [
        migrations.RenameField(
            model_name='studentprofile',
            old_name='major',
            new_name='field_of_study',
        ),
        migrations.RenameField(
            model_name='studentprofile',
            old_name='skills',
            new_name='legacy_skills',
        ),
        migrations.AddField(
            model_name='studentprofile',
            name='skills',
            field=models.ManyToManyField(
                blank=True,
                related_name='student_profiles',
                to='jobs.skill',
                verbose_name='kỹ năng',
            ),
        ),
        migrations.AddField(
            model_name='studentprofile',
            name='interested_category',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='interested_students',
                to='jobs.category',
                verbose_name='ngành nghề quan tâm',
            ),
        ),
        migrations.RunPython(migrate_legacy_skills, restore_legacy_skills),
        migrations.RemoveField(
            model_name='studentprofile',
            name='legacy_skills',
        ),
    ]
