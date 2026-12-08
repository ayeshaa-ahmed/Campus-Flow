import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


SEMESTER_CHOICES = [(number, f'Semester {number}') for number in range(1, 9)]


def validate_academic_session(value):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{4}', value, flags=re.ASCII):
        raise ValidationError('Enter an academic session in YYYY-YYYY format, such as 2024-2028.')
    start_year, end_year = (int(year) for year in value.split('-'))
    if end_year != start_year + 4:
        raise ValidationError('An academic session must cover four years, with the ending year later than the starting year.')


class StudentProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='student_profile',
    )
    student_id = models.CharField(max_length=30, unique=True, blank=True, null=True)
    semester = models.PositiveSmallIntegerField(choices=SEMESTER_CHOICES, blank=True, null=True)
    academic_session = models.CharField(
        max_length=9, blank=True, null=True, validators=[validate_academic_session]
    )
    department = models.CharField(max_length=100, blank=True)
    year_level = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    phone = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['user__last_name', 'user__first_name', 'user__username']

    def clean(self):
        if self.user_id and self.user.role != 'student':
            raise ValidationError({'user': 'A student profile must belong to a student account.'})

    def __str__(self):
        identifier = self.student_id or self.user.username
        name = self.user.get_full_name() or self.user.username
        return f'{identifier} — {name}'
