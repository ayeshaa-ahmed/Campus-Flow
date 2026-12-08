from django.core.exceptions import ValidationError
from django.db import models


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = 'present', 'Present'
        ABSENT = 'absent', 'Absent'

    enrollment = models.ForeignKey('courses.Enrollment', on_delete=models.PROTECT, related_name='attendance_records')
    date = models.DateField()
    status = models.CharField(max_length=8, choices=Status.choices)
    recorded_by = models.ForeignKey('teachers.TeacherProfile', on_delete=models.PROTECT, related_name='attendance_entries')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', 'enrollment__student__user__last_name']
        # The database prevents a second row for this enrollment/date even if a form
        # or view is bypassed.
        constraints = [models.UniqueConstraint(fields=['enrollment', 'date'], name='unique_attendance_per_enrollment_date')]

    def clean(self):
        # Validate the teacher/enrollment relationship in addition to the view's scoped
        # queryset, so invalid model-form writes are rejected too.
        if self.enrollment_id and self.recorded_by_id:
            if self.enrollment.course.teacher_id != self.recorded_by_id:
                raise ValidationError('Attendance can only be recorded by the teacher assigned to this course.')

    def __str__(self):
        return f'{self.enrollment} — {self.date}: {self.get_status_display()}'
