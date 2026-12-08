from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('teachers', '0001_initial')]

    operations = [
        migrations.AlterField(
            model_name='teacherprofile',
            name='staff_id',
            field=models.CharField(blank=True, max_length=30, null=True, unique=True),
        ),
    ]
