from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class TeacherProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='teacher_profile',
    )
    staff_id = models.CharField(max_length=30, unique=True, blank=True, null=True)
    department = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['user__last_name', 'user__first_name', 'user__username']

    def clean(self):
        if self.user_id and self.user.role != 'teacher':
            raise ValidationError({'user': 'A teacher profile must belong to a teacher account.'})

    def __str__(self):
        identifier = self.staff_id or self.user.username
        name = self.user.get_full_name() or self.user.username
        return f'{identifier} — {name}'
