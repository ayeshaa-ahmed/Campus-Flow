from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core import mail
from django.core.management import call_command
from django.contrib.auth.forms import PasswordChangeForm
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.forms import AccountEditForm, AdminAccountCreateForm, PublicRegistrationForm
from accounts.models import User
from attendance.models import Attendance
from courses.models import Course, Enrollment


PASSWORD = 'Secure-Campus-Password-481!'


class AuthenticationWorkflowTests(TestCase):
    def test_public_student_registration_is_pending_and_password_is_hashed(self):
        response = self.client.post(reverse('accounts:register', args=['student']), {
            'username': 'student-one', 'first_name': 'Amina', 'last_name': 'Khan',
            'email': 'amina@example.test', 'student_id': 'S001', 'department': 'Computing',
            'phone': '', 'semester': '3', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='student-one')
        self.assertEqual(user.account_status, User.AccountStatus.PENDING)
        self.assertFalse(user.is_active)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.student_profile.student_id, 'S001')
        self.assertEqual(user.student_profile.semester, 3)
        self.assertEqual(user.student_profile.academic_session, '2024-2028')

    def test_teacher_registration_allows_blank_optional_staff_id_and_phone(self):
        response = self.client.post(reverse('accounts:register', args=['teacher']), {
            'username': 'teacher-no-contact', 'first_name': 'Test', 'last_name': 'Teacher',
            'email': 'teacher-no-contact@example.test', 'staff_id': '', 'phone': '',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertRedirects(response, reverse('accounts:login'))
        user = User.objects.get(username='teacher-no-contact')
        self.assertEqual(user.role, User.Role.TEACHER)
        self.assertEqual(user.account_status, User.AccountStatus.PENDING)
        self.assertIsNone(user.teacher_profile.staff_id)
        self.assertEqual(user.teacher_profile.phone, '')

    def test_duplicate_student_id_is_rejected_within_student_profiles(self):
        existing = User.objects.create_user(username='student-id-owner', email='student-id-owner@example.test', password=PASSWORD,
                                            role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        existing.student_profile.student_id = 'S021'
        existing.student_profile.save()
        form = PublicRegistrationForm(data={
            'username': 'duplicate-student-id', 'first_name': 'Duplicate', 'last_name': 'Student',
            'email': 'duplicate-student-id@example.test', 'student_id': 'S021', 'phone': '',
            'semester': '2', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        }, role=User.Role.STUDENT)
        self.assertFalse(form.is_valid())
        self.assertIn('student_id', form.errors)

    def test_duplicate_teacher_staff_id_is_rejected_within_teacher_profiles(self):
        existing = User.objects.create_user(username='teacher-id-owner', email='teacher-id-owner@example.test', password=PASSWORD,
                                            role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        existing.teacher_profile.staff_id = 'T021'
        existing.teacher_profile.save()
        form = PublicRegistrationForm(data={
            'username': 'duplicate-teacher-id', 'first_name': 'Duplicate', 'last_name': 'Teacher',
            'email': 'duplicate-teacher-id@example.test', 'staff_id': 'T021', 'phone': '',
            'password1': PASSWORD, 'password2': PASSWORD,
        }, role=User.Role.TEACHER)
        self.assertFalse(form.is_valid())
        self.assertIn('staff_id', form.errors)

    def test_valid_student_and_teacher_identifiers_can_coexist(self):
        student_response = self.client.post(reverse('accounts:register', args=['student']), {
            'username': 'student-distinct-id', 'first_name': 'Student', 'last_name': 'Distinct',
            'email': 'student-distinct-id@example.test', 'student_id': 'S022', 'phone': '',
            'semester': '1', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        teacher_response = self.client.post(reverse('accounts:register', args=['teacher']), {
            'username': 'teacher-distinct-id', 'first_name': 'Teacher', 'last_name': 'Distinct',
            'email': 'teacher-distinct-id@example.test', 'staff_id': 'T022', 'phone': '',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertEqual(student_response.status_code, 302)
        self.assertEqual(teacher_response.status_code, 302)
        self.assertEqual(User.objects.get(username='student-distinct-id').student_profile.student_id, 'S022')
        self.assertEqual(User.objects.get(username='teacher-distinct-id').teacher_profile.staff_id, 'T022')

    def test_student_registration_requires_valid_semester_and_academic_session(self):
        base = {
            'username': 'student-academic', 'first_name': 'Student', 'last_name': 'Academic',
            'email': 'student-academic@example.test', 'student_id': '', 'phone': '',
            'semester': '1', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        }
        for missing_field in ('semester', 'academic_session'):
            payload = {**base, missing_field: ''}
            form = PublicRegistrationForm(data=payload, role=User.Role.STUDENT)
            self.assertFalse(form.is_valid())
            self.assertIn(missing_field, form.errors)
        for value in ('0', '9', 'Semester 2'):
            form = PublicRegistrationForm(data={**base, 'semester': value}, role=User.Role.STUDENT)
            self.assertFalse(form.is_valid())
            self.assertIn('semester', form.errors)
        for value in ('2024/2028', '2028-2024', '2024-2027', 'abcd-efgh'):
            form = PublicRegistrationForm(data={**base, 'academic_session': value}, role=User.Role.STUDENT)
            self.assertFalse(form.is_valid())
            self.assertIn('academic_session', form.errors)

    def test_database_trigger_rejects_duplicate_phone_across_profile_types(self):
        student = User.objects.create_user(username='phone-owner-student', email='phone-owner-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        teacher = User.objects.create_user(username='phone-owner-teacher', email='phone-owner-teacher@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        student.student_profile.phone = '03001230021'
        student.student_profile.save()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                teacher.teacher_profile.phone = '03001230021'
                teacher.teacher_profile.save()
        teacher.refresh_from_db()
        self.assertEqual(teacher.teacher_profile.phone, '')

    def test_editing_unrelated_details_preserves_unchanged_legacy_values(self):
        user = User.objects.create_user(username='legacy-edit', email='legacy-edit@example.test', password=PASSWORD,
                                        role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        legacy_profile = SimpleNamespace(
            student_id='legacy-id', phone='+92-invalid-phone', department='Old department', save=Mock(),
        )
        form = AccountEditForm(instance=user, data={
            'first_name': 'Updated', 'last_name': 'Name', 'email': user.email, 'is_active': 'on',
            'department': 'New department', 'identifier': 'legacy-id', 'phone': '+92-invalid-phone',
        })
        with patch('accounts.forms._role_profile', return_value=legacy_profile):
            self.assertTrue(form.is_valid(), form.errors.as_text())
            form.save()
        user.refresh_from_db()
        self.assertEqual(user.first_name, 'Updated')
        self.assertEqual(legacy_profile.student_id, 'legacy-id')
        self.assertEqual(legacy_profile.phone, '+92-invalid-phone')
        legacy_profile.save.assert_called_once()

    def test_changing_legacy_values_to_invalid_or_duplicate_values_is_rejected(self):
        existing = User.objects.create_user(username='current-owner', email='current-owner@example.test', password=PASSWORD,
                                            role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        existing.student_profile.student_id = 'S023'
        existing.student_profile.phone = '03001230023'
        existing.student_profile.save()
        editor = User.objects.create_user(username='legacy-editor', email='legacy-editor@example.test', password=PASSWORD,
                                          role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        legacy_profile = SimpleNamespace(student_id='old-invalid', phone='+92-invalid', department='', save=Mock())
        common = {'first_name': '', 'last_name': '', 'email': editor.email, 'is_active': 'on', 'department': ''}
        invalid_form = AccountEditForm(instance=editor, data={
            **common, 'identifier': 'not-an-id', 'phone': 'not-a-phone',
        })
        with patch('accounts.forms._role_profile', return_value=legacy_profile):
            self.assertFalse(invalid_form.is_valid())
            self.assertIn('identifier', invalid_form.errors)
            self.assertIn('phone', invalid_form.errors)

        duplicate_form = AccountEditForm(instance=editor, data={
            **common, 'identifier': 'S023', 'phone': '03001230023',
        })
        with patch('accounts.forms._role_profile', return_value=legacy_profile):
            self.assertFalse(duplicate_form.is_valid())
            self.assertIn('identifier', duplicate_form.errors)
            self.assertIn('phone', duplicate_form.errors)

    def test_invalid_legacy_ids_and_phone_can_be_cleared(self):
        user = User.objects.create_user(username='legacy-clear', email='legacy-clear@example.test', password=PASSWORD,
                                        role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        legacy_profile = SimpleNamespace(student_id='legacy-id', phone='+92-invalid-phone', department='Old', save=Mock())
        form = AccountEditForm(instance=user, data={
            'first_name': '', 'last_name': '', 'email': user.email, 'is_active': 'on',
            'department': '', 'identifier': '', 'phone': '',
        })
        with patch('accounts.forms._role_profile', return_value=legacy_profile):
            self.assertTrue(form.is_valid(), form.errors.as_text())
            form.save()
        self.assertIsNone(legacy_profile.student_id)
        self.assertEqual(legacy_profile.phone, '')

    def test_registration_shows_only_the_role_relevant_identifier(self):
        student = PublicRegistrationForm(role=User.Role.STUDENT)
        teacher = PublicRegistrationForm(role=User.Role.TEACHER)
        self.assertIn('student_id', student.fields)
        self.assertNotIn('staff_id', student.fields)
        self.assertIn('staff_id', teacher.fields)
        self.assertNotIn('student_id', teacher.fields)

    def test_registration_rejects_invalid_identifiers_and_phone_numbers(self):
        for role, field, value in [
            (User.Role.STUDENT, 'student_id', 'S01'),
            (User.Role.TEACHER, 'staff_id', 'T0001'),
        ]:
            payload = {'username': f'invalid-{role}', 'first_name': 'Test', 'last_name': 'User',
                       'email': f'invalid-{role}@example.test', field: value,
                       'phone': '', 'semester': '1', 'academic_session': '2024-2028',
                       'password1': PASSWORD, 'password2': PASSWORD}
            response = self.client.post(reverse('accounts:register', args=[role]), payload)
            self.assertEqual(response.status_code, 200)
            self.assertFalse(User.objects.filter(username=f'invalid-{role}').exists())
        response = self.client.post(reverse('accounts:register', args=['student']), {
            'username': 'invalid-phone', 'first_name': 'Test', 'last_name': 'User',
            'email': 'invalid-phone@example.test', 'student_id': 'S004', 'phone': '5550100',
            'semester': '1', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='invalid-phone').exists())

    def test_identifier_and_phone_uniqueness_cross_profile_types(self):
        student = User.objects.create_user(username='existing-student', email='existing-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        student.student_profile.student_id = 'S005'
        student.student_profile.phone = '03001234568'
        student.student_profile.save()
        teacher_form = AdminAccountCreateForm(data={
            'username': 'collision-teacher', 'first_name': 'Test', 'last_name': 'Teacher',
            'email': 'collision-teacher@example.test', 'role': User.Role.TEACHER,
            'identifier': 'S005', 'phone': '03001234568',
        })
        self.assertFalse(teacher_form.is_valid())
        self.assertIn('identifier', teacher_form.errors)
        self.assertIn('phone', teacher_form.errors)

    def test_database_triggers_reject_invalid_and_cross_profile_duplicate_values(self):
        student = User.objects.create_user(username='trigger-student', email='trigger-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        teacher = User.objects.create_user(username='trigger-teacher', email='trigger-teacher@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        student.student_profile.student_id = 'S006'
        student.student_profile.phone = '03001234569'
        student.student_profile.save()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                teacher.teacher_profile.staff_id = 'S006'
                teacher.teacher_profile.save()
        teacher.refresh_from_db()
        teacher.teacher_profile.staff_id = 'T006'
        teacher.teacher_profile.save()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                teacher.teacher_profile.phone = '03001234569'
                teacher.teacher_profile.save()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                teacher.teacher_profile.staff_id = 'wrong'
                teacher.teacher_profile.save()
        teacher.refresh_from_db()
        self.assertEqual(teacher.teacher_profile.staff_id, 'T006')
        self.assertEqual(teacher.teacher_profile.phone, '')

    def test_admin_registration_request_queue_shows_pending_student_and_teacher(self):
        student = User.objects.create_user(username='queue-student', email='queue-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.PENDING, is_active=False)
        teacher = User.objects.create_user(username='queue-teacher', email='queue-teacher@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.PENDING, is_active=False)
        admin = User.objects.create_superuser(username='queue-admin', email='queue-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        response = self.client.get(reverse('accounts:registration_requests'))
        self.assertContains(response, student.username)
        self.assertContains(response, teacher.username)
        dashboard = self.client.get(reverse('dashboard:admin'))
        self.assertEqual(dashboard.context['stats']['pending'], 2)

    def test_email_username_password_and_confirmation_validation(self):
        User.objects.create_user(username='taken-name', email='taken@example.test', password=PASSWORD,
                                 role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        base = {
            'first_name': 'Test', 'last_name': 'Person', 'department': '', 'student_id': '',
            'staff_id': '', 'phone': '', 'semester': '1', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        }

        # Django's EmailField checks address syntax; Campus-Flow's clean_email checks duplicates.
        response = self.client.post(reverse('accounts:register', args=['student']), {
            **base, 'username': 'valid-user', 'email': 'not-an-email',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='valid-user').exists())

        response = self.client.post(reverse('accounts:register', args=['student']), {
            **base, 'username': 'another-user', 'email': 'TAKEN@example.test',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='another-user').exists())

        response = self.client.post(reverse('accounts:register', args=['student']), {
            **base, 'username': 'taken-name', 'email': 'new@example.test',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(username='taken-name').count(), 1)

        response = self.client.post(reverse('accounts:register', args=['student']), {
            **base, 'username': 'short-password', 'email': 'short@example.test',
            'password1': 'Short9!Aa', 'password2': 'Short9!Aa',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='short-password').exists())

        response = self.client.post(reverse('accounts:register', args=['student']), {
            **base, 'username': 'ten-char-password', 'email': 'ten@example.test',
            'password1': 'Valid10!Aa', 'password2': 'Valid10!Aa',
        })
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertTrue(User.objects.get(username='ten-char-password').check_password('Valid10!Aa'))

        response = self.client.post(reverse('accounts:register', args=['student']), {
            **base, 'username': 'mismatch', 'email': 'mismatch@example.test',
            'password2': 'Different-Secure-Password-481!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='mismatch').exists())

    def test_minimum_password_length_applies_to_signup_admin_creation_and_change_forms(self):
        user = User.objects.create_user(username='password-rules', email='rules@example.test', password=PASSWORD,
                                        role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        short_admin_form = AdminAccountCreateForm(data={
            'username': 'short-admin-created', 'first_name': 'New', 'last_name': 'Student',
            'email': 'short-admin-created@example.test', 'role': User.Role.STUDENT,
            'semester': '1', 'academic_session': '2024-2028',
            'password1': 'Short9!Aa', 'password2': 'Short9!Aa',
        })
        self.assertFalse(short_admin_form.is_valid())
        self.assertIn('password1', short_admin_form.errors)
        valid_change = PasswordChangeForm(user, data={
            'old_password': PASSWORD, 'new_password1': 'Valid10!Aa', 'new_password2': 'Valid10!Aa',
        })
        self.assertTrue(valid_change.is_valid(), valid_change.errors.as_text())

    def test_admin_account_password_confirmation_is_required(self):
        form = AdminAccountCreateForm(data={
            'username': 'admin-confirm', 'first_name': 'New', 'last_name': 'Teacher',
            'email': 'admin-confirm@example.test', 'role': User.Role.TEACHER,
            'password1': PASSWORD, 'password2': 'Different-Secure-Password-481!',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('password2', form.errors)

    def test_admin_student_account_requires_semester_and_academic_session(self):
        form = AdminAccountCreateForm(data={
            'username': 'missing-student-academics', 'first_name': 'Missing', 'last_name': 'Academic',
            'email': 'missing-student-academics@example.test', 'role': User.Role.STUDENT,
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('semester', form.errors)
        self.assertIn('academic_session', form.errors)

    def test_public_admin_and_edit_forms_require_email(self):
        public_form = PublicRegistrationForm(data={
            'username': 'missing-email', 'first_name': 'No', 'last_name': 'Email', 'email': '',
            'semester': '1', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        }, role=User.Role.STUDENT)
        self.assertFalse(public_form.is_valid())
        self.assertIn('email', public_form.errors)

        admin_form = AdminAccountCreateForm(data={
            'username': 'admin-created', 'first_name': 'Admin', 'last_name': 'Created',
            'email': '', 'role': User.Role.STUDENT,
        })
        self.assertFalse(admin_form.is_valid())
        self.assertIn('email', admin_form.errors)

        user = User.objects.create_user(username='edit-email', email='edit@example.test', password=PASSWORD,
                                        role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        edit_form = AccountEditForm(instance=user, data={
            'first_name': '', 'last_name': '', 'email': '', 'is_active': 'on',
            'department': '', 'identifier': '', 'phone': '',
        })
        self.assertFalse(edit_form.is_valid())
        self.assertIn('email', edit_form.errors)

    def test_database_enforces_nonblank_case_insensitive_email_uniqueness(self):
        User.objects.create_user(username='case-one', email='Unique@Example.test', password=PASSWORD,
                                 role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(username='case-two', email='unique@example.test', password=PASSWORD,
                                         role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(username='blank-email', email='', password=PASSWORD,
                                         role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)

    def test_gmail_address_uses_general_syntax_only_without_inbox_verification(self):
        response = self.client.post(reverse('accounts:register', args=['student']), {
            'username': 'gmail-example', 'first_name': 'Gmail', 'last_name': 'Example',
            'email': 'not-verified@gmail.com', 'student_id': '', 'department': '', 'phone': '',
            'semester': '4', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertEqual(User.objects.get(username='gmail-example').email, 'not-verified@gmail.com')

    def test_public_registration_rejects_administrator_role(self):
        response = self.client.get(reverse('accounts:register', args=['admin']), raise_request_exception=False)
        self.assertEqual(response.status_code, 403)

    def test_pending_registration_can_be_approved_and_then_login(self):
        applicant = User.objects.create_user(
            username='teacher-request', email='teacher@example.test', password=PASSWORD,
            role=User.Role.TEACHER, account_status=User.AccountStatus.PENDING, is_active=False,
        )
        admin = User.objects.create_superuser(username='campus-admin', email='admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:registration_decision', args=[applicant.pk, 'approve']))
        self.assertRedirects(response, reverse('accounts:registration_requests'))
        applicant.refresh_from_db()
        self.assertTrue(applicant.is_active)
        self.assertEqual(applicant.account_status, User.AccountStatus.APPROVED)
        self.client.logout()
        self.assertTrue(self.client.login(username='teacher-request', password=PASSWORD))
        self.assertRedirects(self.client.get(reverse('dashboard:home')), reverse('dashboard:teacher'))

    def test_rejected_account_cannot_login(self):
        User.objects.create_user(
            username='rejected', email='rejected@example.test', password=PASSWORD,
            role=User.Role.STUDENT, account_status=User.AccountStatus.REJECTED, is_active=False,
        )
        self.assertFalse(self.client.login(username='rejected', password=PASSWORD))

    def test_pending_student_and_teacher_get_role_specific_login_messages(self):
        expected = {
            User.Role.STUDENT: 'Your student account is awaiting administrator approval. You will be able to log in once your account has been approved.',
            User.Role.TEACHER: 'Your teacher account is awaiting administrator approval. You will be able to log in once your account has been approved.',
        }
        for role, message in expected.items():
            user = User.objects.create_user(
                username=f'pending-{role}', email=f'pending-{role}@example.test', password=PASSWORD,
                role=role, account_status=User.AccountStatus.PENDING, is_active=False,
            )
            response = self.client.post(reverse('accounts:login'), {'username': user.username, 'password': PASSWORD})
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, message)
            self.assertNotIn('_auth_user_id', self.client.session)
            protected_url = reverse('dashboard:student' if role == User.Role.STUDENT else 'dashboard:teacher')
            self.assertEqual(self.client.get(protected_url).status_code, 302)

    def test_rejected_student_and_teacher_get_rejection_message(self):
        for role in (User.Role.STUDENT, User.Role.TEACHER):
            user = User.objects.create_user(
                username=f'rejected-{role}', email=f'rejected-{role}@example.test', password=PASSWORD,
                role=role, account_status=User.AccountStatus.REJECTED, is_active=False,
            )
            response = self.client.post(reverse('accounts:login'), {'username': user.username, 'password': PASSWORD})
            self.assertContains(response, 'Your registration has been rejected.')
            self.assertNotIn('_auth_user_id', self.client.session)

    def test_deactivated_student_and_teacher_get_deactivation_message(self):
        for role in (User.Role.STUDENT, User.Role.TEACHER):
            user = User.objects.create_user(
                username=f'deactivated-{role}', email=f'deactivated-{role}@example.test', password=PASSWORD,
                role=role, account_status=User.AccountStatus.APPROVED, is_active=True,
            )
            user.is_active = False
            user.save(update_fields=['is_active'])
            response = self.client.post(reverse('accounts:login'), {'username': user.username, 'password': PASSWORD})
            self.assertContains(response, 'Your account has been deactivated. Please contact the administrator for assistance.')
            self.assertNotIn('_auth_user_id', self.client.session)

    def test_incorrect_password_never_reveals_account_status(self):
        user = User.objects.create_user(
            username='private-pending', email='private-pending@example.test', password=PASSWORD,
            role=User.Role.STUDENT, account_status=User.AccountStatus.PENDING, is_active=False,
        )
        response = self.client.post(reverse('accounts:login'), {
            'username': user.username, 'password': 'incorrect-password',
        })
        self.assertContains(response, 'Please enter a correct username and password.')
        self.assertNotContains(response, 'awaiting administrator approval')
        self.assertNotContains(response, 'rejected')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_redirects_by_role_rejects_bad_password_and_logout_ends_session(self):
        student = User.objects.create_user(username='learner', email='learner@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.assertFalse(self.client.login(username='learner', password='incorrect-password'))
        self.assertTrue(self.client.login(username='learner', password=PASSWORD))
        self.assertRedirects(self.client.get(reverse('dashboard:home')), reverse('dashboard:student'))
        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertRedirects(self.client.get(reverse('dashboard:home')), f"{reverse('accounts:login')}?next=/")

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_admin_can_create_student_with_assigned_password_and_academic_details(self):
        admin = User.objects.create_superuser(username='admin', email='admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_create'), {
            'username': 'new-student', 'first_name': 'Noor', 'last_name': 'Ali',
            'email': 'noor@example.test', 'role': User.Role.STUDENT,
            'department': 'Science', 'identifier': 'S002', 'phone': '',
            'semester': '5', 'academic_session': '2024-2028',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertRedirects(response, reverse('accounts:people', args=['student']))
        user = User.objects.get(username='new-student')
        self.assertTrue(user.is_active)
        self.assertEqual(user.account_status, User.AccountStatus.APPROVED)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.student_profile.semester, 5)
        self.assertEqual(user.student_profile.academic_session, '2024-2028')
        details = self.client.get(reverse('accounts:person_detail', args=[user.pk]))
        self.assertContains(details, 'Semester 5')
        self.assertContains(details, '2024-2028')
        self.assertEqual(mail.outbox, [])
        self.client.logout()
        self.assertTrue(self.client.login(username='new-student', password=PASSWORD))
        self.assertRedirects(self.client.get(reverse('dashboard:home')), reverse('dashboard:student'))
        profile_page = self.client.get(reverse('students:my_profile'))
        self.assertContains(profile_page, 'Semester 5')
        self.assertContains(profile_page, '2024-2028')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_admin_can_create_teacher_with_assigned_password(self):
        admin = User.objects.create_superuser(username='teacher-admin', email='teacher-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_create'), {
            'username': 'new-teacher', 'first_name': 'Omar', 'last_name': 'Teacher',
            'email': 'new-teacher@example.test', 'role': User.Role.TEACHER,
            'department': 'Computing', 'identifier': 'T002', 'phone': '',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertRedirects(response, reverse('accounts:people', args=['teacher']))
        user = User.objects.get(username='new-teacher')
        self.assertEqual(user.role, User.Role.TEACHER)
        self.assertTrue(user.is_active)
        self.assertEqual(user.account_status, User.AccountStatus.APPROVED)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.teacher_profile.staff_id, 'T002')
        self.assertEqual(mail.outbox, [])
        self.client.logout()
        self.assertTrue(self.client.login(username='new-teacher', password=PASSWORD))
        self.assertRedirects(self.client.get(reverse('dashboard:home')), reverse('dashboard:teacher'))

    def test_admin_account_creation_rejects_password_mismatch_and_weak_password(self):
        admin = User.objects.create_superuser(username='password-admin', email='password-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        payload = {
            'username': 'invalid-password-user', 'first_name': 'Invalid', 'last_name': 'Password',
            'email': 'invalid-password-user@example.test', 'role': User.Role.TEACHER,
            'password1': PASSWORD, 'password2': 'Different-Secure-Password-481!',
        }
        response = self.client.post(reverse('accounts:person_create'), payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn('password2', response.context['form'].errors)
        self.assertFalse(User.objects.filter(username='invalid-password-user').exists())

        response = self.client.post(reverse('accounts:person_create'), {
            **payload, 'username': 'weak-password-user', 'email': 'weak-password@example.test',
            'password1': '1234567890', 'password2': '1234567890',
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('password1', response.context['form'].errors)
        self.assertFalse(User.objects.filter(username='weak-password-user').exists())

    def test_anonymous_user_cannot_view_admin_registration_requests(self):
        response = self.client.get(reverse('accounts:registration_requests'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)

    def test_student_cannot_post_admin_approval(self):
        student = User.objects.create_user(username='learner', email='learner@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        applicant = User.objects.create_user(username='pending', email='pending@example.test', password=PASSWORD,
                                             role=User.Role.STUDENT, account_status=User.AccountStatus.PENDING, is_active=False)
        self.client.force_login(student)
        response = self.client.post(reverse('accounts:registration_decision', args=[applicant.pk, 'approve']), raise_request_exception=False)
        self.assertEqual(response.status_code, 403)
        applicant.refresh_from_db()
        self.assertEqual(applicant.account_status, User.AccountStatus.PENDING)

    def test_admin_can_reject_pending_registration(self):
        admin = User.objects.create_superuser(username='campus-admin', email='admin@example.test', password=PASSWORD)
        applicant = User.objects.create_user(username='pending-teacher', email='pending@example.test', password=PASSWORD,
                                             role=User.Role.TEACHER, account_status=User.AccountStatus.PENDING, is_active=False)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:registration_decision', args=[applicant.pk, 'reject']))
        self.assertRedirects(response, reverse('accounts:registration_requests'))
        applicant.refresh_from_db()
        self.assertEqual(applicant.account_status, User.AccountStatus.REJECTED)
        self.assertFalse(applicant.is_active)

    def test_admin_can_approve_pending_student_and_teacher(self):
        admin = User.objects.create_superuser(username='approve-pending-admin', email='approve-pending-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        for role in (User.Role.STUDENT, User.Role.TEACHER):
            with self.subTest(role=role):
                applicant = User.objects.create_user(username=f'pending-{role}', email=f'pending-{role}@example.test', password=PASSWORD,
                                                     role=role, account_status=User.AccountStatus.PENDING, is_active=False)
                response = self.client.post(reverse('accounts:registration_decision', args=[applicant.pk, 'approve']))
                self.assertRedirects(response, reverse('accounts:registration_requests'))
                applicant.refresh_from_db()
                self.assertEqual(applicant.account_status, User.AccountStatus.APPROVED)
                self.assertTrue(applicant.is_active)

    def test_admin_can_approve_rejected_student_and_teacher(self):
        admin = User.objects.create_superuser(username='approve-rejected-admin', email='approve-rejected-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        for role in (User.Role.STUDENT, User.Role.TEACHER):
            with self.subTest(role=role):
                applicant = User.objects.create_user(username=f'rejected-{role}', email=f'rejected-{role}@example.test', password=PASSWORD,
                                                     role=role, account_status=User.AccountStatus.REJECTED, is_active=False)
                self.client.post(reverse('accounts:registration_decision', args=[applicant.pk, 'approve']))
                applicant.refresh_from_db()
                self.assertEqual(applicant.account_status, User.AccountStatus.APPROVED)
                self.assertTrue(applicant.is_active)

    def test_admin_can_reopen_rejected_student_and_teacher(self):
        admin = User.objects.create_superuser(username='reopen-admin', email='reopen-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        for role in (User.Role.STUDENT, User.Role.TEACHER):
            with self.subTest(role=role):
                applicant = User.objects.create_user(username=f'reopen-{role}', email=f'reopen-{role}@example.test', password=PASSWORD,
                                                     role=role, account_status=User.AccountStatus.REJECTED, is_active=False)
                self.client.post(reverse('accounts:registration_decision', args=[applicant.pk, 'reopen']))
                applicant.refresh_from_db()
                self.assertEqual(applicant.account_status, User.AccountStatus.PENDING)
                self.assertFalse(applicant.is_active)

    def test_admin_can_reject_previously_approved_account(self):
        admin = User.objects.create_superuser(username='reject-approved-admin', email='reject-approved-admin@example.test', password=PASSWORD)
        applicant = User.objects.create_user(username='approved-to-reject', email='approved-to-reject@example.test', password=PASSWORD,
                                             role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.client.force_login(admin)
        self.client.post(reverse('accounts:registration_decision', args=[applicant.pk, 'reject']))
        applicant.refresh_from_db()
        self.assertEqual(applicant.account_status, User.AccountStatus.REJECTED)
        self.assertFalse(applicant.is_active)

    def test_registration_status_actions_are_post_only(self):
        admin = User.objects.create_superuser(username='post-only-admin', email='post-only-admin@example.test', password=PASSWORD)
        applicant = User.objects.create_user(username='post-only-applicant', email='post-only@example.test', password=PASSWORD,
                                             role=User.Role.STUDENT, account_status=User.AccountStatus.PENDING, is_active=False)
        self.client.force_login(admin)
        response = self.client.get(reverse('accounts:registration_decision', args=[applicant.pk, 'approve']))
        self.assertEqual(response.status_code, 405)
        applicant.refresh_from_db()
        self.assertEqual(applicant.account_status, User.AccountStatus.PENDING)

    def test_admin_registration_status_navigation_includes_all_states(self):
        admin = User.objects.create_superuser(username='status-nav-admin', email='status-nav-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        for status, label in ((User.AccountStatus.PENDING, 'Pending'), (User.AccountStatus.REJECTED, 'Rejected'),
                              (User.AccountStatus.APPROVED, 'Approved')):
            response = self.client.get(reverse('accounts:registration_requests'), {'status': status})
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, label)

    def test_admin_can_edit_and_deactivate_then_reactivate_account(self):
        admin = User.objects.create_superuser(username='campus-admin', email='admin@example.test', password=PASSWORD)
        student = User.objects.create_user(username='learner', email='learner@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.client.force_login(admin)
        detail = reverse('accounts:person_detail', args=[student.pk])
        self.assertEqual(self.client.get(detail).status_code, 200)
        response = self.client.post(reverse('accounts:person_edit', args=[student.pk]), {
            'first_name': 'Updated', 'last_name': 'Learner', 'email': 'updated@example.test',
            'is_active': 'on', 'department': 'Computing', 'identifier': 'S003', 'phone': '03001234567',
            'semester': '6', 'academic_session': '2024-2028',
        })
        self.assertRedirects(response, detail)
        student.refresh_from_db()
        self.assertEqual(student.first_name, 'Updated')
        self.assertEqual(student.student_profile.student_id, 'S003')
        self.assertEqual(student.student_profile.semester, 6)
        self.assertEqual(student.student_profile.academic_session, '2024-2028')
        self.client.post(reverse('accounts:toggle_account', args=[student.pk]))
        student.refresh_from_db()
        self.assertFalse(student.is_active)
        self.client.post(reverse('accounts:toggle_account', args=[student.pk]))
        student.refresh_from_db()
        self.assertTrue(student.is_active)

    def test_admin_can_deactivate_and_reactivate_student_and_teacher_accounts(self):
        admin = User.objects.create_superuser(username='status-admin', email='status-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        for role in (User.Role.STUDENT, User.Role.TEACHER):
            user = User.objects.create_user(
                username=f'status-{role}', email=f'status-{role}@example.test', password=PASSWORD,
                role=role, account_status=User.AccountStatus.APPROVED, is_active=True,
            )
            toggle_url = reverse('accounts:toggle_account', args=[user.pk])
            self.client.post(toggle_url)
            user.refresh_from_db()
            self.assertFalse(user.is_active)
            self.client.logout()
            self.assertFalse(self.client.login(username=user.username, password=PASSWORD))
            self.client.force_login(admin)
            self.client.post(toggle_url)
            user.refresh_from_db()
            self.assertTrue(user.is_active)
            self.client.logout()
            self.assertTrue(self.client.login(username=user.username, password=PASSWORD))
            self.client.logout()
            self.client.force_login(admin)

    def test_admin_can_delete_student_without_academic_records_after_confirmation(self):
        admin = User.objects.create_superuser(username='delete-admin', email='delete-admin@example.test', password=PASSWORD)
        student = User.objects.create_user(username='delete-student', email='delete-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.client.force_login(admin)
        url = reverse('accounts:person_delete', args=[student.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertTrue(User.objects.filter(pk=student.pk).exists())
        response = self.client.post(url)
        self.assertRedirects(response, reverse('accounts:people', args=['student']))
        self.assertFalse(User.objects.filter(pk=student.pk).exists())

    def test_protected_student_records_prevent_account_deletion(self):
        admin = User.objects.create_superuser(username='protected-admin', email='protected-admin@example.test', password=PASSWORD)
        teacher = User.objects.create_user(username='protected-teacher', email='protected-teacher@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        student = User.objects.create_user(username='protected-student', email='protected-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        course = Course.objects.create(code='DEL-101', title='Protected Course', credit_hours=3,
                                       teacher=teacher.teacher_profile)
        enrollment = Enrollment.objects.create(student=student.student_profile, course=course)
        attendance = Attendance.objects.create(enrollment=enrollment, date='2026-12-01', status='present',
                                               recorded_by=teacher.teacher_profile)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_delete', args=[student.pk]))
        self.assertRedirects(response, reverse('accounts:person_detail', args=[student.pk]))
        self.assertTrue(User.objects.filter(pk=student.pk).exists())
        self.assertTrue(Enrollment.objects.filter(pk=enrollment.pk).exists())
        self.assertTrue(Attendance.objects.filter(pk=attendance.pk).exists())

    def test_protected_teacher_course_prevents_account_deletion(self):
        admin = User.objects.create_superuser(username='teacher-delete-admin', email='teacher-delete-admin@example.test', password=PASSWORD)
        teacher = User.objects.create_user(username='teacher-with-course', email='teacher-with-course@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        course = Course.objects.create(code='TDEL-101', title='Assigned Course', credit_hours=3,
                                       teacher=teacher.teacher_profile)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_delete', args=[teacher.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(pk=teacher.pk).exists())
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())

    def test_student_with_only_inactive_enrollment_can_be_deleted(self):
        admin = User.objects.create_superuser(username='inactive-delete-admin', email='inactive-delete-admin@example.test', password=PASSWORD)
        teacher = User.objects.create_user(username='inactive-delete-teacher', email='inactive-delete-teacher@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        student = User.objects.create_user(username='inactive-delete-student', email='inactive-delete-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        course = Course.objects.create(code='HIST-101', title='History Only', credit_hours=3,
                                       teacher=teacher.teacher_profile)
        enrollment = Enrollment.objects.create(student=student.student_profile, course=course,
                                               status=Enrollment.Status.INACTIVE)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_delete', args=[student.pk]))
        self.assertRedirects(response, reverse('accounts:people', args=['student']))
        self.assertFalse(User.objects.filter(pk=student.pk).exists())
        self.assertFalse(Enrollment.objects.filter(pk=enrollment.pk).exists())
        self.assertTrue(Course.objects.filter(pk=course.pk).exists())

    def test_inactive_enrollment_with_attendance_blocks_student_deletion_and_preserves_history(self):
        admin = User.objects.create_superuser(username='attendance-delete-admin', email='attendance-delete-admin@example.test', password=PASSWORD)
        teacher = User.objects.create_user(username='attendance-delete-teacher', email='attendance-delete-teacher@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        student = User.objects.create_user(username='attendance-delete-student', email='attendance-delete-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        course = Course.objects.create(code='HIST-102', title='Attendance History', credit_hours=3,
                                       teacher=teacher.teacher_profile)
        enrollment = Enrollment.objects.create(student=student.student_profile, course=course,
                                               status=Enrollment.Status.INACTIVE)
        record = Attendance.objects.create(enrollment=enrollment, date='2026-12-01', status=Attendance.Status.PRESENT,
                                           recorded_by=teacher.teacher_profile)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_delete', args=[student.pk]))
        self.assertRedirects(response, reverse('accounts:person_detail', args=[student.pk]))
        self.assertTrue(User.objects.filter(pk=student.pk).exists())
        self.assertTrue(Enrollment.objects.filter(pk=enrollment.pk).exists())
        self.assertTrue(Attendance.objects.filter(pk=record.pk).exists())

    def test_teacher_can_be_deleted_after_course_reassignment_without_protected_history(self):
        admin = User.objects.create_superuser(username='reassign-admin', email='reassign-admin@example.test', password=PASSWORD)
        teacher = User.objects.create_user(username='reassign-teacher', email='reassign-teacher@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        replacement = User.objects.create_user(username='replacement-teacher', email='replacement-teacher@example.test', password=PASSWORD,
                                               role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        course = Course.objects.create(code='REAS-101', title='Reassigned Course', credit_hours=3,
                                       teacher=teacher.teacher_profile)
        course.teacher = replacement.teacher_profile
        course.save(update_fields=['teacher'])
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_delete', args=[teacher.pk]))
        self.assertRedirects(response, reverse('accounts:people', args=['teacher']))
        self.assertFalse(User.objects.filter(pk=teacher.pk).exists())
        self.assertEqual(Course.objects.get(pk=course.pk).teacher, replacement.teacher_profile)

    def test_teacher_attendance_history_blocks_deletion_after_course_reassignment(self):
        admin = User.objects.create_superuser(username='teacher-history-admin', email='teacher-history-admin@example.test', password=PASSWORD)
        teacher = User.objects.create_user(username='teacher-history', email='teacher-history@example.test', password=PASSWORD,
                                           role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        replacement = User.objects.create_user(username='teacher-history-replacement', email='teacher-history-replacement@example.test', password=PASSWORD,
                                               role=User.Role.TEACHER, account_status=User.AccountStatus.APPROVED, is_active=True)
        student = User.objects.create_user(username='teacher-history-student', email='teacher-history-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        course = Course.objects.create(code='REAS-102', title='Historical Course', credit_hours=3,
                                       teacher=teacher.teacher_profile)
        enrollment = Enrollment.objects.create(student=student.student_profile, course=course,
                                               status=Enrollment.Status.INACTIVE)
        record = Attendance.objects.create(enrollment=enrollment, date='2026-12-02', status=Attendance.Status.PRESENT,
                                           recorded_by=teacher.teacher_profile)
        course.teacher = replacement.teacher_profile
        course.save(update_fields=['teacher'])
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_delete', args=[teacher.pk]))
        self.assertRedirects(response, reverse('accounts:person_detail', args=[teacher.pk]))
        self.assertTrue(User.objects.filter(pk=teacher.pk).exists())
        self.assertTrue(Attendance.objects.filter(pk=record.pk).exists())

    def test_admin_can_delete_other_non_superuser_admin_when_privileged_admin_remains(self):
        requester = User.objects.create_superuser(username='admin-delete-requester', email='admin-delete-requester@example.test', password=PASSWORD)
        target = User.objects.create_user(username='admin-delete-target', email='admin-delete-target@example.test', password=PASSWORD,
                                         role=User.Role.ADMIN, account_status=User.AccountStatus.APPROVED,
                                         is_active=True, is_staff=True)
        self.client.force_login(requester)
        response = self.client.post(reverse('accounts:person_delete', args=[target.pk]))
        self.assertRedirects(response, reverse('dashboard:admin'))
        self.assertFalse(User.objects.filter(pk=target.pk).exists())
        self.assertTrue(User.objects.filter(pk=requester.pk, is_superuser=True).exists())

    def test_non_admin_cannot_delete_account(self):
        student = User.objects.create_user(username='delete-permission-student', email='delete-permission-student@example.test', password=PASSWORD,
                                           role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        target = User.objects.create_user(username='delete-permission-target', email='delete-permission-target@example.test', password=PASSWORD,
                                          role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.client.force_login(student)
        response = self.client.post(reverse('accounts:person_delete', args=[target.pk]), raise_request_exception=False)
        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=target.pk).exists())

    def test_student_management_cannot_delete_administrator_or_last_admin(self):
        admin = User.objects.create_superuser(username='last-admin', email='last-admin@example.test', password=PASSWORD)
        self.client.force_login(admin)
        response = self.client.post(reverse('accounts:person_delete', args=[admin.pk]), raise_request_exception=False)
        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=admin.pk, is_superuser=True).exists())

    def test_administrator_accounts_are_listed_and_detail_is_accessible(self):
        admin = User.objects.create_superuser(username='admin-list-viewer', email='admin-list-viewer@example.test', password=PASSWORD)
        target = User.objects.create_user(username='admin-list-target', email='admin-list-target@example.test', password=PASSWORD,
                                          role=User.Role.ADMIN, account_status=User.AccountStatus.APPROVED,
                                          is_active=True, is_staff=True)
        self.client.force_login(admin)
        listing = self.client.get(reverse('accounts:people', args=[User.Role.ADMIN]))
        self.assertContains(listing, target.username)
        detail = self.client.get(reverse('accounts:person_detail', args=[target.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Superuser access')
        self.assertContains(detail, 'Delete account')
        self.assertNotContains(detail, reverse('accounts:person_edit', args=[target.pk]))

    def test_admin_detail_explains_self_and_last_admin_deletion_blocks(self):
        admin = User.objects.create_superuser(username='admin-detail-self', email='admin-detail-self@example.test', password=PASSWORD)
        self.client.force_login(admin)
        detail = self.client.get(reverse('accounts:person_detail', args=[admin.pk]))
        self.assertContains(detail, 'You cannot delete your currently signed-in administrator account.')
        self.assertNotContains(detail, reverse('accounts:person_delete', args=[admin.pk]))

    def test_eligible_admin_detail_links_to_confirmed_deletion(self):
        requester = User.objects.create_superuser(username='admin-detail-requester', email='admin-detail-requester@example.test', password=PASSWORD)
        target = User.objects.create_user(username='admin-detail-target', email='admin-detail-target@example.test', password=PASSWORD,
                                          role=User.Role.ADMIN, account_status=User.AccountStatus.APPROVED,
                                          is_active=True, is_staff=True)
        self.client.force_login(requester)
        detail = self.client.get(reverse('accounts:person_detail', args=[target.pk]))
        self.assertContains(detail, reverse('accounts:person_delete', args=[target.pk]))
        confirmation = self.client.get(reverse('accounts:person_delete', args=[target.pk]))
        self.assertEqual(confirmation.status_code, 200)

    def test_createsuperuser_creates_campus_flow_admin_with_privileges(self):
        with patch.dict('os.environ', {'DJANGO_SUPERUSER_PASSWORD': PASSWORD}):
            call_command('createsuperuser', username='command-admin', email='command-admin@example.test',
                         interactive=False, verbosity=0)
        created = User.objects.get(username='command-admin')
        self.assertEqual(created.role, User.Role.ADMIN)
        self.assertEqual(created.account_status, User.AccountStatus.APPROVED)
        self.assertTrue(created.is_active)
        self.assertTrue(created.is_staff)
        self.assertTrue(created.is_superuser)
        self.assertTrue(created.check_password(PASSWORD))

    def test_admin_dashboard_loads_database_statistics(self):
        admin = User.objects.create_superuser(username='campus-admin', email='admin@example.test', password=PASSWORD)
        User.objects.create_user(username='learner', email='learner@example.test', password=PASSWORD,
                                 role=User.Role.STUDENT, account_status=User.AccountStatus.APPROVED, is_active=True)
        self.client.force_login(admin)
        response = self.client.get(reverse('dashboard:admin'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['stats']['students'], 1)
