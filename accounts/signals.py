from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import User


@receiver(post_save, sender=User)
def create_role_profile(sender, instance, created, **kwargs):
    # Create exactly the role-specific profile when its user row is first inserted.
    # Local imports avoid loading profile models before Django has registered the apps.
    if not created:
        return
    if instance.role == User.Role.STUDENT:
        from students.models import StudentProfile
        StudentProfile.objects.get_or_create(user=instance)
    elif instance.role == User.Role.TEACHER:
        from teachers.models import TeacherProfile
        TeacherProfile.objects.get_or_create(user=instance)
