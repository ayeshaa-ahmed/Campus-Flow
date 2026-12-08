from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from attendance.models import Attendance
from courses.models import Course, Enrollment


PASSWORD = 'Secure-Campus-Password-481!'


class CompleteCampusWorkflowTests(TestCase):
    def test_student_and_teacher_registration_to_attendance_summary(self):
        student_payload = {
            'username': 'student-one', 'first_name': 'Amina', 'last_name': 'Student',
            'email': 'student@example.test', 'student_id': 'S001', 'department': 'Computing',
            'phone': '', 'semester': '2', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        }
        teacher_payload = {
            'username': 'teacher-one', 'first_name': 'Omar', 'last_name': 'Teacher',
            'email': 'teacher@example.test', 'staff_id': 'T001', 'department': 'Computing',
            'phone': '', 'password1': PASSWORD, 'password2': PASSWORD,
        }
        self.client.post(reverse('accounts:register', args=['student']), student_payload)
        self.client.post(reverse('accounts:register', args=['teacher']), teacher_payload)
        student = User.objects.get(username='student-one')
        teacher = User.objects.get(username='teacher-one')
        self.assertEqual(student.account_status, User.AccountStatus.PENDING)
        self.assertEqual(teacher.account_status, User.AccountStatus.PENDING)

        admin = User.objects.create_superuser(username='admin', email='admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        self.client.post(reverse('accounts:registration_decision', args=[student.pk, 'approve']))
        self.client.post(reverse('accounts:registration_decision', args=[teacher.pk, 'approve']))
        course_response = self.client.post(reverse('courses:create'), {
            'code': 'CS-101', 'title': 'Campus Computing', 'description': 'Core computing course',
            'credit_hours': 3, 'teacher': teacher.teacher_profile.pk, 'is_active': 'on',
        })
        course = Course.objects.get(code='CS-101')
        self.assertRedirects(course_response, reverse('courses:detail', args=[course.pk]))
        self.client.post(reverse('courses:detail', args=[course.pk]), {'student': student.student_profile.pk})
        enrollment = Enrollment.objects.get(student=student.student_profile, course=course)

        teacher_client = self.client_class()
        self.assertTrue(teacher_client.login(username=teacher.username, password=PASSWORD))
        self.assertEqual(teacher_client.get(reverse('dashboard:teacher')).status_code, 200)
        record_response = teacher_client.post(reverse('attendance:record', args=[course.pk]), {
            'date': '2026-11-03', f'attendance_{enrollment.pk}': 'present',
        })
        self.assertEqual(record_response.status_code, 302)
        self.assertTrue(Attendance.objects.filter(enrollment=enrollment, date='2026-11-03', status='present').exists())

        student_client = self.client_class()
        self.assertTrue(student_client.login(username=student.username, password=PASSWORD))
        dashboard = student_client.get(reverse('dashboard:student'))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, '100.0%')
        self.assertContains(dashboard, 'Campus Computing')


class PageRenderingSmokeTests(TestCase):
    def test_public_and_role_specific_pages_render(self):
        password = 'Secure-Campus-Password-481!'
        student = User.objects.create_user(username='student', email='student@example.test', password=password,
                                           first_name='Amina', role=User.Role.STUDENT,
                                           account_status=User.AccountStatus.APPROVED, is_active=True)
        teacher = User.objects.create_user(username='teacher', email='teacher@example.test', password=password,
                                           first_name='Omar', role=User.Role.TEACHER,
                                           account_status=User.AccountStatus.APPROVED, is_active=True)
        admin = User.objects.create_superuser(username='admin', email='admin@example.test', password=password)
        course = Course.objects.create(code='SMK-101', title='Rendering Smoke Test', credit_hours=3,
                                       teacher=teacher.teacher_profile)
        enrollment = Enrollment.objects.create(student=student.student_profile, course=course)
        attendance = Attendance.objects.create(enrollment=enrollment, date='2026-11-10', status='present',
                                               recorded_by=teacher.teacher_profile)

        public_pages = [
            reverse('accounts:login'),
            reverse('accounts:register', args=['student']),
            reverse('accounts:register', args=['teacher']),
        ]
        for url in public_pages:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

        self.client.force_login(admin)
        admin_pages = [
            reverse('dashboard:admin'), reverse('accounts:registration_requests'),
            reverse('accounts:people', args=['student']), reverse('accounts:people', args=['teacher']),
            reverse('accounts:person_create'), reverse('accounts:person_detail', args=[student.pk]),
            reverse('accounts:person_edit', args=[student.pk]), reverse('courses:list'),
            reverse('courses:create'), reverse('courses:detail', args=[course.pk]),
            reverse('courses:edit', args=[course.pk]),
        ]
        for url in admin_pages:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

        self.client.force_login(teacher)
        teacher_pages = [
            reverse('dashboard:teacher'), reverse('teachers:my_profile'),
            reverse('attendance:teacher_courses'), reverse('attendance:teacher_course_detail', args=[course.pk]),
            reverse('attendance:record', args=[course.pk]), reverse('attendance:history', args=[course.pk]),
            reverse('attendance:edit', args=[attendance.pk]),
        ]
        for url in teacher_pages:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

        self.client.force_login(student)
        student_pages = [
            reverse('dashboard:student'), reverse('students:my_profile'), reverse('attendance:my_attendance'),
            reverse('accounts:password_change'),
        ]
        for url in student_pages:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
