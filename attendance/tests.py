from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from unittest.mock import patch

from accounts.models import User
from attendance.models import Attendance
from courses.models import Course, Enrollment


PASSWORD = 'Secure-Campus-Password-481!'


class AttendancePermissionAndSummaryTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(username='teacher', email='teacher@example.test', password=PASSWORD,
                                                role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.other_teacher = User.objects.create_user(username='other-teacher', email='other@example.test', password=PASSWORD,
                                                      role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.student = User.objects.create_user(username='student', email='student@example.test', password=PASSWORD,
                                                first_name='Sara', role=User.Role.STUDENT,
                                                account_status=User.AccountStatus.APPROVED, is_active=True)
        self.other_student = User.objects.create_user(username='other-student', email='other-student@example.test', password=PASSWORD,
                                                      first_name='Private', role=User.Role.STUDENT,
                                                      account_status=User.AccountStatus.APPROVED, is_active=True)
        self.course = Course.objects.create(code='CS-101', title='Introduction to Computing', credit_hours=3,
                                            teacher=self.teacher.teacher_profile)
        self.other_course = Course.objects.create(code='MTH-201', title='Private Mathematics Course', credit_hours=3,
                                                  teacher=self.other_teacher.teacher_profile)
        self.enrollment = Enrollment.objects.create(student=self.student.student_profile, course=self.course)
        self.other_enrollment = Enrollment.objects.create(student=self.other_student.student_profile, course=self.other_course)

    def test_assigned_teacher_can_record_and_edit_attendance(self):
        self.client.force_login(self.teacher)
        url = reverse('attendance:record', args=[self.course.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        response = self.client.post(url, {'date': '2026-10-01', f'attendance_{self.enrollment.pk}': 'present'})
        self.assertRedirects(response, reverse('attendance:history', args=[self.course.pk]))
        entry = Attendance.objects.get(enrollment=self.enrollment, date='2026-10-01')
        self.assertEqual(entry.status, Attendance.Status.PRESENT)
        self.assertEqual(entry.recorded_by, self.teacher.teacher_profile)

    def test_teacher_roster_history_and_attendance_edit_pages(self):
        self.client.force_login(self.teacher)
        roster = self.client.get(reverse('attendance:teacher_course_detail', args=[self.course.pk]))
        self.assertEqual(roster.status_code, 200)
        self.assertContains(roster, 'Sara')
        record = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-10', status='present',
                                           recorded_by=self.teacher.teacher_profile)
        history_url = reverse('attendance:history', args=[self.course.pk])
        self.assertEqual(self.client.get(history_url).status_code, 200)
        response = self.client.post(reverse('attendance:edit', args=[record.pk]), {
            'date': '2026-10-10', 'status': 'absent',
        })
        self.assertRedirects(response, history_url)
        record.refresh_from_db()
        self.assertEqual(record.status, Attendance.Status.ABSENT)

    def test_attendance_edit_rejects_duplicate_enrollment_date_with_helpful_error(self):
        record = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-10', status='present',
                                           recorded_by=self.teacher.teacher_profile)
        conflicting = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-12', status='absent',
                                                recorded_by=self.teacher.teacher_profile)
        self.client.force_login(self.teacher)

        response = self.client.post(reverse('attendance:edit', args=[record.pk]), {
            'date': '2026-10-12', 'status': 'absent',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An attendance record already exists for this enrollment on that date.')
        record.refresh_from_db()
        conflicting.refresh_from_db()
        self.assertEqual(record.date.isoformat(), '2026-10-10')
        self.assertEqual(record.status, Attendance.Status.PRESENT)
        self.assertEqual(conflicting.date.isoformat(), '2026-10-12')
        self.assertEqual(conflicting.status, Attendance.Status.ABSENT)

    def test_attendance_edit_handles_save_time_integrity_error(self):
        record = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-13', status='present',
                                           recorded_by=self.teacher.teacher_profile)
        self.client.force_login(self.teacher)

        with patch.object(Attendance, 'save', side_effect=IntegrityError('simulated concurrent duplicate')):
            response = self.client.post(reverse('attendance:edit', args=[record.pk]), {
                'date': '2026-10-14', 'status': 'absent',
            })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An attendance record already exists for this enrollment on that date.')
        record.refresh_from_db()
        self.assertEqual(record.date.isoformat(), '2026-10-13')
        self.assertEqual(record.status, Attendance.Status.PRESENT)

    def test_teacher_cannot_read_or_post_for_unassigned_course(self):
        self.client.force_login(self.teacher)
        detail_url = reverse('attendance:teacher_course_detail', args=[self.other_course.pk])
        response = self.client.get(detail_url, raise_request_exception=False)
        self.assertEqual(response.status_code, 404)
        record_url = reverse('attendance:record', args=[self.other_course.pk])
        response = self.client.post(record_url, {'date': '2026-10-02', f'attendance_{self.other_enrollment.pk}': 'present'}, raise_request_exception=False)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Attendance.objects.filter(enrollment=self.other_enrollment).exists())

    def test_attendance_database_constraint_prevents_duplicate_session(self):
        Attendance.objects.create(enrollment=self.enrollment, date='2026-10-03', status='present', recorded_by=self.teacher.teacher_profile)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Attendance.objects.create(enrollment=self.enrollment, date='2026-10-03', status='absent', recorded_by=self.teacher.teacher_profile)

    def test_student_can_only_see_own_attendance(self):
        Attendance.objects.create(enrollment=self.other_enrollment, date='2026-10-04', status='absent', recorded_by=self.other_teacher.teacher_profile)
        self.client.force_login(self.student)
        response = self.client.get(reverse('attendance:my_attendance'), {'course': self.other_course.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['records'].count(), 0)
        self.assertNotContains(response, 'Private Mathematics Course')

    def test_attendance_history_filters_valid_dates_and_handles_invalid_dates(self):
        matching = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-15', status='present',
                                             recorded_by=self.teacher.teacher_profile)
        Attendance.objects.create(enrollment=self.enrollment, date='2026-10-16', status='absent',
                                  recorded_by=self.teacher.teacher_profile)
        self.client.force_login(self.teacher)
        url = reverse('attendance:history', args=[self.course.pk])
        response = self.client.get(url, {'date': '2026-10-15'})
        self.assertEqual(list(response.context['records']), [matching])
        response = self.client.get(url, {'date': 'not-a-date'}, raise_request_exception=False)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['records'].count(), 0)
        self.assertIsNotNone(response.context['date_error'])

    def test_student_course_filter_is_optional_validated_and_private(self):
        own = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-17', status='present',
                                        recorded_by=self.teacher.teacher_profile)
        self.client.force_login(self.student)
        url = reverse('attendance:my_attendance')
        response = self.client.get(url)
        self.assertEqual(list(response.context['records']), [own])
        response = self.client.get(url, {'course': 'not-a-number'}, raise_request_exception=False)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['records'].count(), 0)
        self.assertIsNotNone(response.context['course_error'])
        response = self.client.get(url, {'course': self.other_course.pk})
        self.assertEqual(response.context['records'].count(), 0)

    def test_student_cannot_post_to_attendance_recording_or_edit(self):
        record = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-05', status='present', recorded_by=self.teacher.teacher_profile)
        self.client.force_login(self.student)
        response = self.client.post(reverse('attendance:record', args=[self.course.pk]),
                                    {'date': '2026-10-05', f'attendance_{self.enrollment.pk}': 'absent'}, raise_request_exception=False)
        self.assertEqual(response.status_code, 403)
        response = self.client.post(reverse('attendance:edit', args=[record.pk]), {'date': '2026-10-05', 'status': 'absent'}, raise_request_exception=False)
        self.assertEqual(response.status_code, 403)
        record.refresh_from_db()
        self.assertEqual(record.status, Attendance.Status.PRESENT)

    def test_student_dashboard_calculates_attendance_percentage_safely(self):
        Attendance.objects.create(enrollment=self.enrollment, date='2026-10-06', status='present', recorded_by=self.teacher.teacher_profile)
        Attendance.objects.create(enrollment=self.enrollment, date='2026-10-07', status='present', recorded_by=self.teacher.teacher_profile)
        Attendance.objects.create(enrollment=self.enrollment, date='2026-10-08', status='absent', recorded_by=self.teacher.teacher_profile)
        self.client.force_login(self.student)
        response = self.client.get(reverse('dashboard:student'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '66.7%')
        self.assertContains(response, '2/3')

    def test_zero_sessions_returns_zero_percentage(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('dashboard:student'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '0%')

    def test_inactive_course_preserves_history_and_closes_new_attendance(self):
        record = Attendance.objects.create(enrollment=self.enrollment, date='2026-10-11', status='present',
                                           recorded_by=self.teacher.teacher_profile)
        self.course.is_active = False
        self.course.save()
        self.client.force_login(self.teacher)
        response = self.client.get(reverse('attendance:record', args=[self.course.pk]), raise_request_exception=False)
        self.assertEqual(response.status_code, 404)
        history = self.client.get(reverse('attendance:history', args=[self.course.pk]))
        self.assertContains(history, '2026')
        self.assertTrue(Attendance.objects.filter(pk=record.pk).exists())

    def test_student_profile_is_derived_from_authenticated_user(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse('students:my_profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sara')
        self.assertNotContains(response, 'Private')
