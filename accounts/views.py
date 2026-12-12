from django.contrib import messages
from django.contrib.auth.views import LoginView, PasswordChangeView, PasswordChangeDoneView
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from accounts.forms import (AccountEditForm, AdminAccountCreateForm, CampusAuthenticationForm,
                            PublicRegistrationForm)
from accounts.models import User
from accounts.permissions import roles_required
from courses.models import Course, Enrollment


class CampusLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = CampusAuthenticationForm

    def form_valid(self, form):
        user = form.get_user()
        # Django's AuthenticationForm checks credentials and active status; approval is
        # an additional Campus-Flow rule before a session may be created.
        if user.account_status != User.AccountStatus.APPROVED:
            form.add_error(None, 'Your account is awaiting administrator approval or has been rejected.')
            return self.form_invalid(form)
        return super().form_valid(form)


def register(request, role):
    # Public registration is intentionally limited to non-administrator roles.
    if role not in (User.Role.STUDENT, User.Role.TEACHER):
        raise PermissionDenied
    form = PublicRegistrationForm(request.POST or None, role=role)
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
        except IntegrityError:
            form.add_error(None, 'An account already uses that ID or phone number. Please review the values and try again.')
        else:
            messages.success(request, 'Your registration was submitted. You can sign in after an administrator approves it.')
            return redirect('accounts:login')
    return render(request, 'accounts/register.html', {'form': form, 'role': role})


@roles_required(User.Role.ADMIN)
def registration_requests(request):
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', User.AccountStatus.PENDING)
    if status not in (User.AccountStatus.PENDING, User.AccountStatus.REJECTED, User.AccountStatus.APPROVED):
        status = User.AccountStatus.PENDING
    users = User.objects.filter(role__in=[User.Role.STUDENT, User.Role.TEACHER], account_status=status).order_by('date_joined')
    if status == User.AccountStatus.APPROVED:
        users = users.filter(is_active=True)
    elif status == User.AccountStatus.REJECTED:
        users = User.objects.filter(role__in=[User.Role.STUDENT, User.Role.TEACHER], account_status=status).order_by('date_joined')
    if query:
        users = users.filter(Q(username__icontains=query) | Q(first_name__icontains=query) |
                             Q(last_name__icontains=query) | Q(email__icontains=query))
    status_choices = [(User.AccountStatus.PENDING, 'Pending'), (User.AccountStatus.REJECTED, 'Rejected'),
                      (User.AccountStatus.APPROVED, 'Approved')]
    if status == User.AccountStatus.APPROVED:
        users = User.objects.filter(role__in=[User.Role.STUDENT, User.Role.TEACHER], account_status=status).order_by('date_joined')
    return render(request, 'admin_dashboard/registration_requests.html',
                  {'users': users, 'query': query, 'status': status, 'status_choices': status_choices})


@roles_required(User.Role.ADMIN)
@require_POST
def registration_decision(request, user_id, decision):
    if decision not in ('approve', 'reject', 'reopen'):
        raise PermissionDenied
    user = get_object_or_404(User, pk=user_id, role__in=[User.Role.STUDENT, User.Role.TEACHER])
    if decision == 'reopen' and user.account_status != User.AccountStatus.REJECTED:
        messages.error(request, 'Only rejected registrations can be reopened.')
        return redirect('accounts:registration_requests')
    if decision == 'approve' and user.account_status not in (User.AccountStatus.PENDING, User.AccountStatus.REJECTED):
        messages.error(request, 'Only pending or rejected registrations can be approved.')
        return redirect('accounts:registration_requests')
    if decision == 'reject' and user.account_status not in (User.AccountStatus.PENDING, User.AccountStatus.APPROVED):
        messages.error(request, 'This registration cannot be rejected from its current state.')
        return redirect('accounts:registration_requests')
    if decision == 'reopen':
        user.account_status = User.AccountStatus.PENDING
        user.is_active = False
        user.save()
        messages.success(request, f'{user.get_full_name() or user.username} was returned to pending review.')
        return redirect('accounts:registration_requests')
    if decision == 'approve':
        user.account_status = User.AccountStatus.APPROVED
        user.is_active = True
        user.save()
        messages.success(request, f'{user.get_full_name() or user.username} was approved.')
    else:
        user.account_status = User.AccountStatus.REJECTED
        user.is_active = False
        user.save()
        messages.info(request, f'{user.get_full_name() or user.username} was rejected.')
    return redirect('accounts:registration_requests')


@roles_required(User.Role.ADMIN)
def people_list(request, role):
    if role not in (User.Role.STUDENT, User.Role.TEACHER, User.Role.ADMIN):
        raise PermissionDenied
    query = request.GET.get('q', '').strip()
    users = User.objects.filter(role=role).order_by('last_name', 'first_name', 'username')
    if query:
        users = users.filter(Q(username__icontains=query) | Q(first_name__icontains=query) |
                             Q(last_name__icontains=query) | Q(email__icontains=query))
    return render(request, 'admin_dashboard/people_list.html', {'users': users, 'role': role, 'query': query})


@roles_required(User.Role.ADMIN)
def person_detail(request, user_id):
    user = get_object_or_404(User, pk=user_id, role__in=[User.Role.ADMIN, User.Role.STUDENT, User.Role.TEACHER])
    if user.role == User.Role.TEACHER:
        courses = Course.objects.filter(teacher=user.teacher_profile)
        enrollments = None
    elif user.role == User.Role.STUDENT:
        enrollments = user.student_profile.enrollments.select_related('course').order_by('course__code')
        courses = Course.objects.none()
    else:
        courses = Course.objects.none()
        enrollments = None
    deletion_block_reason = None
    if user.role == User.Role.ADMIN:
        if user.pk == request.user.pk:
            deletion_block_reason = 'You cannot delete your currently signed-in administrator account.'
        elif user.is_active and user.account_status == User.AccountStatus.APPROVED and user.is_staff:
            remaining = User.objects.filter(role=User.Role.ADMIN, is_active=True,
                                            account_status=User.AccountStatus.APPROVED,
                                            is_staff=True).exclude(pk=user.pk)
            if not remaining.exists():
                deletion_block_reason = 'This is the last active administrator with essential administrative privileges.'
            elif user.is_superuser and not remaining.filter(is_superuser=True).exists():
                deletion_block_reason = 'This is the last active superuser.'
    has_active_enrollments = (
        enrollments.filter(status=Enrollment.Status.ACTIVE).exists()
        if enrollments is not None else False
    )
    return render(request, 'admin_dashboard/person_detail.html',
                  {'person': user, 'courses': courses, 'enrollments': enrollments,
                   'has_active_enrollments': has_active_enrollments,
                   'deletion_block_reason': deletion_block_reason})


@roles_required(User.Role.ADMIN)
def person_create(request):
    form = AdminAccountCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            user = form.save()
        except IntegrityError:
            form.add_error(None, 'An account already uses that ID or phone number. Please review the values and try again.')
        else:
            messages.success(request, f'Account created for {user.get_full_name() or user.username}. They can sign in with the password you assigned.')
            return redirect('accounts:people', role=user.role)
    return render(request, 'admin_dashboard/person_form.html', {'form': form, 'title': 'Create student or teacher account'})


@roles_required(User.Role.ADMIN)
def person_edit(request, user_id):
    user = get_object_or_404(User, pk=user_id, role__in=[User.Role.STUDENT, User.Role.TEACHER])
    form = AccountEditForm(request.POST or None, instance=user)
    if request.method == 'POST' and form.is_valid():
        try:
            form.save()
        except IntegrityError:
            form.add_error(None, 'An account already uses that ID or phone number. Please review the values and try again.')
        else:
            messages.success(request, 'Account details were saved.')
            return redirect('accounts:person_detail', user_id=user.pk)
    return render(request, 'admin_dashboard/person_form.html', {'form': form, 'title': f'Edit {user.get_full_name() or user.username}'})


@roles_required(User.Role.ADMIN)
@require_POST
def toggle_account(request, user_id):
    user = get_object_or_404(User, pk=user_id, role__in=[User.Role.STUDENT, User.Role.TEACHER])
    if user.account_status != User.AccountStatus.APPROVED:
        messages.error(request, 'Only approved accounts can be activated or deactivated.')
        return redirect('accounts:person_detail', user_id=user.pk)
    user.is_active = not user.is_active
    user.save(update_fields=['is_active'])
    messages.success(request, f'{user.get_full_name() or user.username} is now {"active" if user.is_active else "inactive"}.')
    return redirect('accounts:person_detail', user_id=user.pk)


@roles_required(User.Role.ADMIN)
@require_http_methods(['GET', 'POST'])
def person_delete(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    if user.pk == request.user.pk:
        raise PermissionDenied('You cannot delete your currently signed-in administrator account.')
    if user.role == User.Role.ADMIN:
        if user.is_active and user.account_status == User.AccountStatus.APPROVED and user.is_staff:
            remaining_admins = User.objects.filter(role=User.Role.ADMIN, is_active=True,
                                                   account_status=User.AccountStatus.APPROVED,
                                                   is_staff=True).exclude(pk=user.pk)
            if not remaining_admins.exists():
                raise PermissionDenied('This is the last active administrator with essential administrative privileges and cannot be deleted.')
            if user.is_superuser and not remaining_admins.filter(is_superuser=True).exists():
                raise PermissionDenied('This is the last active superuser and cannot be deleted.')
    elif user.role not in (User.Role.STUDENT, User.Role.TEACHER):
        raise PermissionDenied
    if request.method == 'GET':
        return render(request, 'admin_dashboard/person_delete.html', {'person': user})

    role = user.role
    profile = user.student_profile if role == User.Role.STUDENT else user.teacher_profile if role == User.Role.TEACHER else None
    if role == User.Role.STUDENT:
        active = list(Enrollment.objects.filter(student=profile, status=Enrollment.Status.ACTIVE)
                      .select_related('course').values_list('course__code', 'course__title'))
        if active:
            labels = ', '.join(f'{code} {title}' for code, title in active)
            messages.error(request, f'Active enrollments must be resolved before deletion: {labels}.')
            return redirect('accounts:person_detail', user_id=user.pk)
    if role == User.Role.TEACHER:
        assigned = list(Course.objects.filter(teacher=profile).values_list('code', 'title'))
        if assigned:
            labels = ', '.join(f'{code} {title}' for code, title in assigned)
            messages.error(request, f'Reassign these courses before deleting this teacher: {labels}.')
            return redirect('accounts:person_detail', user_id=user.pk)
    try:
        # Remove only the profile and account. PROTECT relationships raise and roll the
        # transaction back before a referenced academic record can be deleted.
        with transaction.atomic():
            if role == User.Role.STUDENT:
                # Only empty inactive enrollment shells are removable. Any attendance
                # linked to them remains protected and causes a safe rollback below.
                Enrollment.objects.filter(student=profile, status=Enrollment.Status.INACTIVE,
                                          attendance_records__isnull=True).delete()
            if profile is not None:
                profile.delete()
            user.delete()
    except ProtectedError as error:
        protected = next(iter(error.protected_objects), None)
        protected_model = protected._meta.verbose_name_plural if protected else 'protected academic records'
        protected_id = getattr(protected, 'pk', None)
        if role == User.Role.TEACHER:
            courses = Course.objects.filter(teacher=profile).values_list('code', 'title')
            labels = ', '.join(f'{code} {title}' for code, title in courses)
            reason = f'Reassign these courses before deleting this teacher: {labels}.' if labels else f'The account is referenced by protected {protected_model}.'
        else:
            identifier = f' (record #{protected_id})' if protected_id is not None else ''
            reason = f'This account is referenced by protected {protected_model}{identifier}; academic history was preserved. Deactivate the account instead.'
        messages.error(request, reason)
        return redirect('accounts:person_detail', user_id=user.pk) if role != User.Role.ADMIN else redirect('dashboard:admin')
    messages.success(request, 'The account was permanently deleted.')
    return redirect('accounts:people', role=role) if role != User.Role.ADMIN else redirect('dashboard:admin')
