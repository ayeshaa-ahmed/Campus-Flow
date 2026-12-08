from django.db import migrations, models
import students.models


class Migration(migrations.Migration):
    dependencies = [('students', '0002_alter_studentprofile_student_id')]

    operations = [
        migrations.AddField(
            model_name='studentprofile',
            name='semester',
            field=models.PositiveSmallIntegerField(
                blank=True,
                choices=[(number, f'Semester {number}') for number in range(1, 9)],
                null=True,
            ),
        ),
        migrations.AddField(
            model_name='studentprofile',
            name='academic_session',
            field=models.CharField(
                blank=True, max_length=9, null=True,
                validators=[students.models.validate_academic_session],
            ),
        ),
    ]
