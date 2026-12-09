from django.contrib.auth import get_user_model
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.urls import reverse

from teachers.models import TeacherProfile


User = get_user_model()


class TeacherProfileTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username='profile-teacher', email='teacher@example.test', password='Secure-pass-123',
            role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True,
        )
        self.profile = TeacherProfile.objects.get(user=self.teacher)

    def test_profile_route_shows_only_signed_in_teachers_profile(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse('teachers:my_profile'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['profile'], self.profile)

    def test_profile_route_rejects_other_roles(self):
        student = User.objects.create_user(
            username='profile-student', email='student@example.test', password='Secure-pass-123',
            role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True,
        )
        self.client.force_login(student)

        self.assertEqual(self.client.get(reverse('teachers:my_profile')).status_code, 403)

    def test_teacher_profile_is_one_to_one_and_protected_from_account_deletion(self):
        self.assertEqual(self.profile.user, self.teacher)
        with self.assertRaises(ProtectedError):
            self.teacher.delete()
        self.assertTrue(TeacherProfile.objects.filter(pk=self.profile.pk).exists())
