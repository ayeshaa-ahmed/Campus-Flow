from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone


class User(AbstractUser):
    # Extend Django's built-in username/password account instead of creating a second auth system.
    email = models.EmailField()

    class Role(models.TextChoices):
        ADMIN = 'admin', 'Administrator'
        TEACHER = 'teacher', 'Teacher'
        STUDENT = 'student', 'Student'

    class AccountStatus(models.TextChoices):
        PENDING = 'pending', 'Pending approval'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.STUDENT)
    account_status = models.CharField(max_length=12, choices=AccountStatus.choices, default=AccountStatus.PENDING)
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'user'
        verbose_name_plural = 'users'
        constraints = [
            # Enforce case-insensitive uniqueness and nonblank email even for direct ORM writes.
            models.UniqueConstraint(Lower('email'), name='unique_user_email_case_insensitive'),
            models.CheckConstraint(condition=~Q(email=''), name='user_email_not_blank'),
        ]

    def save(self, *args, **kwargs):
        # A Django superuser is always treated as an approved Campus-Flow administrator.
        if self.is_superuser:
            self.role = self.Role.ADMIN
            self.account_status = self.AccountStatus.APPROVED
            self.is_staff = True
        if self.account_status == self.AccountStatus.APPROVED and self.approved_at is None:
            self.approved_at = timezone.now()
        # Pending and rejected applicants must not authenticate, even if another caller
        # accidentally tries to save them as active.
        if self.account_status != self.AccountStatus.APPROVED:
            self.is_active = False
        super().save(*args, **kwargs)

    @property
    def is_pending_approval(self):
        return self.account_status == self.AccountStatus.PENDING

    def __str__(self):
        return f'{self.get_full_name() or self.username} ({self.get_role_display()})'
