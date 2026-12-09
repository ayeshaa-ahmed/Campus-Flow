from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from attendance.models import Attendance
from courses.forms import CourseForm
from courses.models import Course, Enrollment
from courses.services import activate_enrollment, deactivate_enrollment


PASSWORD = 'Secure-Campus-Password-481!'


class CourseAndEnrollmentTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='admin', email='admin@example.test', password=PASSWORD)
        self.teacher = User.objects.create_user(username='teacher', email='teacher@example.test', password=PASSWORD,
                                                role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.student = User.objects.create_user(username='student', email='student@example.test', password=PASSWORD,
                                                role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.course = Course.objects.create(code='BIO-101', title='Foundations of Biology', credit_hours=3,
                                            teacher=self.teacher.teacher_profile)

    def test_admin_can_create_course_and_duplicate_code_is_rejected(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('courses:create'), {
            'code': 'BIO-101', 'title': 'Duplicate Course', 'description': '', 'credit_hours': 3,
            'teacher': self.teacher.teacher_profile.pk, 'is_active': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Course.objects.filter(code='BIO-101').count(), 1)
        form = CourseForm(data={'code': 'BIO-101', 'title': 'Duplicate', 'credit_hours': 3,
                                'teacher': self.teacher.teacher_profile.pk, 'is_active': True})
        self.assertFalse(form.is_valid())

    def test_active_enrollment_is_unique_and_reactivation_preserves_attendance(self):
        enrollment, created = activate_enrollment(student=self.student.student_profile, course=self.course)
        self.assertTrue(created)
        Attendance.objects.create(enrollment=enrollment, date='2026-09-01', status=Attendance.Status.PRESENT,
                                  recorded_by=self.teacher.teacher_profile)
        with self.assertRaises(ValidationError):
            activate_enrollment(student=self.student.student_profile, course=self.course)
        deactivate_enrollment(enrollment)
        self.assertEqual(enrollment.attendance_records.count(), 1)
        reactivated, created = activate_enrollment(student=self.student.student_profile, course=self.course)
        self.assertFalse(created)
        self.assertEqual(reactivated.pk, enrollment.pk)
        self.assertEqual(reactivated.status, Enrollment.Status.ACTIVE)
        self.assertIsNotNone(reactivated.reactivated_at)
        self.assertIsNotNone(reactivated.deactivated_at)
        self.assertEqual(reactivated.attendance_records.count(), 1)

    def test_inactive_enrollment_cannot_reactivate_while_another_active_record_exists(self):
        old, _ = activate_enrollment(student=self.student.student_profile, course=self.course)
        deactivate_enrollment(old)
        new = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        with self.assertRaises(ValidationError):
            activate_enrollment(student=old.student, course=old.course)
        self.assertEqual(Enrollment.objects.filter(student=old.student, course=old.course, status='active').count(), 1)

    def test_database_constraint_blocks_second_active_enrollment(self):
        Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Enrollment.objects.create(student=self.student.student_profile, course=self.course)

    def test_inactive_course_rejects_new_enrollment_but_preserves_existing(self):
        enrollment = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        self.course.is_active = False
        self.course.save()
        with self.assertRaises(ValidationError):
            activate_enrollment(student=self.student.student_profile, course=self.course)
        self.assertEqual(Enrollment.objects.get(pk=enrollment.pk).status, Enrollment.Status.ACTIVE)

    def test_teacher_cannot_be_assigned_to_another_teachers_attendance(self):
        another = User.objects.create_user(username='another', email='another@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        enrollment = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        entry = Attendance(enrollment=enrollment, date='2026-09-02', status='present', recorded_by=another.teacher_profile)
        with self.assertRaises(ValidationError):
            entry.full_clean()

    def test_course_deactivation_keeps_enrollment_and_attendance(self):
        enrollment = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        Attendance.objects.create(enrollment=enrollment, date='2026-09-03', status='absent', recorded_by=self.teacher.teacher_profile)
        self.client.force_login(self.admin)
        response = self.client.post(reverse('courses:toggle', args=[self.course.pk]))
        self.assertRedirects(response, reverse('courses:detail', args=[self.course.pk]))
        self.course.refresh_from_db()
        self.assertFalse(self.course.is_active)
        self.assertTrue(Enrollment.objects.filter(pk=enrollment.pk).exists())
        self.assertEqual(Attendance.objects.filter(enrollment=enrollment).count(), 1)

    def test_non_admin_cannot_manage_courses(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('courses:list'), raise_request_exception=False)
        self.assertEqual(response.status_code, 403)

    def test_admin_course_pages_assign_teacher_and_enroll_students(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('courses:list')).status_code, 200)
        detail_url = reverse('courses:detail', args=[self.course.pk])
        self.assertEqual(self.client.get(detail_url).status_code, 200)
        response = self.client.post(detail_url, {'student': self.student.student_profile.pk})
        self.assertRedirects(response, detail_url)
        self.assertTrue(Enrollment.objects.filter(student=self.student.student_profile, course=self.course,
                                                  status=Enrollment.Status.ACTIVE).exists())

    def test_course_edit_changes_teacher_assignment(self):
        replacement = User.objects.create_user(username='replacement', email='replacement@example.test', password=PASSWORD,
                                               role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.client.force_login(self.admin)
        response = self.client.post(reverse('courses:edit', args=[self.course.pk]), {
            'code': 'BIO-101', 'title': 'Biology, revised', 'description': 'Updated course details',
            'credit_hours': 4, 'teacher': replacement.teacher_profile.pk, 'is_active': 'on',
        })
        self.assertRedirects(response, reverse('courses:detail', args=[self.course.pk]))
        self.course.refresh_from_db()
        self.assertEqual(self.course.teacher, replacement.teacher_profile)
        self.assertEqual(self.course.credit_hours, 4)

    def test_student_dashboard_separates_active_and_historical_enrollments(self):
        active = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        old_course = Course.objects.create(code='BIO-102', title='Previous Biology', credit_hours=3,
                                           teacher=self.teacher.teacher_profile)
        historical = Enrollment.objects.create(student=self.student.student_profile, course=old_course,
                                                status=Enrollment.Status.INACTIVE)
        self.client.force_login(self.student)
        response = self.client.get(reverse('dashboard:student'))
        self.assertEqual([row.pk for row in response.context['active_enrollments']], [active.pk])
        self.assertEqual([row.pk for row in response.context['historical_enrollments']], [historical.pk])
        self.assertContains(response, 'Active Courses')
        self.assertContains(response, 'Historical / Inactive Courses')
        self.assertContains(response, 'BIO-101')
        self.assertContains(response, 'BIO-102')

    def test_student_detail_separates_enrollment_and_course_status(self):
        active_enrollment = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        inactive_course = Course.objects.create(code='BIO-103', title='Archived Course', credit_hours=3,
                                                 teacher=self.teacher.teacher_profile, is_active=False)
        inactive_enrollment = Enrollment.objects.create(student=self.student.student_profile, course=inactive_course,
                                                        status=Enrollment.Status.INACTIVE)
        self.client.force_login(self.admin)
        response = self.client.get(reverse('accounts:person_detail', args=[self.student.pk]))
        self.assertContains(response, 'Active enrollment')
        self.assertContains(response, 'Inactive enrollment')
        self.assertContains(response, 'Course inactive')
        self.assertEqual(set(response.context['enrollments']), {active_enrollment, inactive_enrollment})

    def test_student_detail_shows_active_empty_state_and_historical_enrollment(self):
        historical = Enrollment.objects.create(student=self.student.student_profile, course=self.course,
                                               status=Enrollment.Status.INACTIVE)
        self.client.force_login(self.admin)
        response = self.client.get(reverse('accounts:person_detail', args=[self.student.pk]))
        self.assertContains(response, 'No active course enrollments.')
        self.assertContains(response, 'Inactive enrollment')
        self.assertContains(response, self.course.title)
        self.assertNotContains(response, 'Active enrollment')
        self.assertEqual(list(response.context['enrollments']), [historical])

    def test_unenrollment_changes_only_the_enrollment_and_preserves_course_active_state(self):
        enrollment = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        Attendance.objects.create(enrollment=enrollment, date='2026-09-04', status=Attendance.Status.PRESENT,
                                  recorded_by=self.teacher.teacher_profile)
        other_student = User.objects.create_user(username='other-student', email='other-student@example.test', password=PASSWORD,
                                                 role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        other_enrollment = Enrollment.objects.create(student=other_student.student_profile, course=self.course)
        self.client.force_login(self.admin)
        response = self.client.post(reverse('courses:enrollment_toggle', args=[enrollment.pk]))
        self.assertEqual(response.status_code, 302)
        enrollment.refresh_from_db()
        other_enrollment.refresh_from_db()
        self.course.refresh_from_db()
        self.assertEqual(enrollment.status, Enrollment.Status.INACTIVE)
        self.assertEqual(other_enrollment.status, Enrollment.Status.ACTIVE)
        self.assertTrue(self.course.is_active)
        self.assertEqual(Attendance.objects.filter(enrollment=enrollment).count(), 1)

    def test_inactive_enrollment_is_excluded_from_active_counts(self):
        Enrollment.objects.create(student=self.student.student_profile, course=self.course,
                                  status=Enrollment.Status.INACTIVE)
        self.client.force_login(self.admin)
        response = self.client.get(reverse('dashboard:admin'))
        self.assertEqual(response.context['stats']['enrollments'], 0)
        detail = self.client.get(reverse('courses:detail', args=[self.course.pk]))
        self.assertContains(detail, 'Inactive')

    def test_reactivated_enrollment_returns_to_active_dashboard_list(self):
        enrollment = Enrollment.objects.create(student=self.student.student_profile, course=self.course,
                                              status=Enrollment.Status.INACTIVE)
        self.client.force_login(self.admin)
        self.client.post(reverse('courses:enrollment_toggle', args=[enrollment.pk]))
        self.client.force_login(self.student)
        response = self.client.get(reverse('dashboard:student'))
        self.assertEqual([row.pk for row in response.context['active_enrollments']], [enrollment.pk])
        self.assertEqual(response.context['historical_enrollments'], [])
