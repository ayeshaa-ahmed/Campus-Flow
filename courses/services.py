from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from courses.models import Enrollment


@transaction.atomic
def activate_enrollment(*, student, course):
    # Centralize add/reactivate rules so every caller preserves history consistently.
    if not course.is_active:
        raise ValidationError('Students cannot be enrolled in an inactive course.')
    if not student.user.is_active or student.user.account_status != 'approved':
        raise ValidationError('Only active, approved students can be enrolled.')
    record = Enrollment.objects.select_for_update().filter(student=student, course=course).first()
    if record and record.status == Enrollment.Status.ACTIVE:
        raise ValidationError('This student already has an active enrollment in the course.')
    if record:
        # Reuse the historical row: linked attendance is deliberately not deleted.
        record.status = Enrollment.Status.ACTIVE
        record.reactivated_at = timezone.now()
        record.full_clean()
        record.save(update_fields=['status', 'reactivated_at'])
        return record, False
    record = Enrollment(student=student, course=course, status=Enrollment.Status.ACTIVE)
    record.full_clean()
    record.save()
    return record, True


@transaction.atomic
def deactivate_enrollment(enrollment):
    if enrollment.status == Enrollment.Status.INACTIVE:
        return enrollment
    enrollment.status = Enrollment.Status.INACTIVE
    enrollment.deactivated_at = timezone.now()
    enrollment.save(update_fields=['status', 'deactivated_at'])
    return enrollment
