from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Course(models.Model):
    # unique=True is enforced both by ModelForm validation and a database unique index.
    code = models.CharField(max_length=20, unique=True)
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    credit_hours = models.PositiveSmallIntegerField(default=3)
    teacher = models.ForeignKey('teachers.TeacherProfile', on_delete=models.PROTECT, related_name='courses')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['code']

    def clean(self):
        # A foreign key guarantees a teacher profile exists; this check ensures it
        # belongs to an approved, active teacher account.
        if self.teacher_id and (not self.teacher.user.is_active or self.teacher.user.account_status != 'approved' or self.teacher.user.role != 'teacher'):
            raise ValidationError({'teacher': 'Assign an active teacher account.'})

    def __str__(self):
        return f'{self.code} — {self.title}'


class Enrollment(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    student = models.ForeignKey('students.StudentProfile', on_delete=models.PROTECT, related_name='enrollments')
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name='enrollments')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    reactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['course__code', 'student__user__last_name']
        # Inactive history may coexist, but the database permits at most one active
        # student/course pair, including requests that bypass the HTML form.
        constraints = [models.UniqueConstraint(fields=['student', 'course'], condition=Q(status='active'), name='unique_active_student_course_enrollment')]

    def clean(self):
        if self.student_id and self.student.user.role != 'student':
            raise ValidationError({'student': 'Enrollment requires a student account.'})

    def __str__(self):
        return f'{self.student} — {self.course.code} ({self.get_status_display()})'
