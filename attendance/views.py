from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import roles_required
from attendance.forms import AttendanceDateForm, AttendanceEditForm
from attendance.models import Attendance
from courses.models import Course, Enrollment


@roles_required(User.Role.TEACHER)
def assigned_courses(request):
    courses = Course.objects.filter(teacher=request.user.teacher_profile).annotate(
        active_students=Count('enrollments', filter=Q(enrollments__status=Enrollment.Status.ACTIVE))
    )
    return render(request, 'teacher_dashboard/course_list.html', {'courses': courses})


@roles_required(User.Role.TEACHER)
def teacher_course_detail(request, course_id):
    course = get_object_or_404(Course.objects.filter(teacher=request.user.teacher_profile), pk=course_id)
    enrollments = course.enrollments.filter(status=Enrollment.Status.ACTIVE).select_related('student__user')
    return render(request, 'teacher_dashboard/course_detail.html', {'course': course, 'enrollments': enrollments})


@roles_required(User.Role.TEACHER)
def record_attendance(request, course_id):
    # Filtering by the logged-in teacher's profile blocks direct URL access to another
    # teacher's course; inactive courses remain readable but cannot accept new sessions.
    course = get_object_or_404(Course.objects.filter(teacher=request.user.teacher_profile, is_active=True), pk=course_id)
    today = timezone.localdate()
    selected_date = today
    if request.method == 'GET' and request.GET.get('date'):
        try:
            selected_date = date.fromisoformat(request.GET['date'])
        except ValueError:
            selected_date = today
    enrollments = list(course.enrollments.filter(status=Enrollment.Status.ACTIVE).select_related('student__user'))
    existing = {entry.enrollment_id: entry for entry in Attendance.objects.filter(enrollment__in=enrollments, date=selected_date)}
    for enrollment in enrollments:
        enrollment.attendance_status = existing[enrollment.pk].status if enrollment.pk in existing else ''
    form = AttendanceDateForm(initial={'date': selected_date})
    if request.method == 'POST':
        form = AttendanceDateForm(request.POST)
        if form.is_valid():
            selected_date = form.cleaned_data['date']
            invalid = False
            for enrollment in enrollments:
                # Only accept the current active roster's exact present/absent choices.
                status = request.POST.get(f'attendance_{enrollment.pk}')
                if status not in Attendance.Status.values:
                    form.add_error(None, 'Choose present or absent for every enrolled student.')
                    invalid = True
                    break
            if not invalid:
                try:
                    with transaction.atomic():
                        # update_or_create edits a same-day record instead of duplicating it.
                        for enrollment in enrollments:
                            entry, _ = Attendance.objects.update_or_create(
                                enrollment=enrollment,
                                date=selected_date,
                                defaults={'status': request.POST[f'attendance_{enrollment.pk}'],
                                          'recorded_by': request.user.teacher_profile},
                            )
                            entry.full_clean()
                    messages.success(request, f'Attendance saved for {selected_date:%b %d, %Y}.')
                    return redirect(f'{request.path}?date={selected_date.isoformat()}')
                except (IntegrityError, ValidationError):
                    form.add_error(None, 'Attendance could not be saved. Refresh the page and try again.')
    existing = {entry.enrollment_id: entry for entry in Attendance.objects.filter(enrollment__in=enrollments, date=selected_date)}
    for enrollment in enrollments:
        enrollment.attendance_status = existing[enrollment.pk].status if enrollment.pk in existing else ''
    return render(request, 'attendance/record.html', {
        'course': course, 'enrollments': enrollments, 'existing': existing,
        'form': form, 'selected_date': selected_date,
    })


@roles_required(User.Role.TEACHER)
def attendance_history(request, course_id):
    course = get_object_or_404(Course.objects.filter(teacher=request.user.teacher_profile), pk=course_id)
    records = Attendance.objects.filter(enrollment__course=course).select_related('enrollment__student__user')
    date_filter = request.GET.get('date', '')
    date_error = None
    if date_filter:
        try:
            parsed_date = date.fromisoformat(date_filter)
        except ValueError:
            records = records.none()
            date_error = 'Enter a valid date.'
        else:
            records = records.filter(date=parsed_date)
    return render(request, 'attendance/history.html', {'course': course, 'records': records, 'date_filter': date_filter, 'date_error': date_error})


@roles_required(User.Role.TEACHER)
def attendance_edit(request, attendance_id):
    # Scope lookup before editing, so an ID belonging to another teacher returns 404.
    record = get_object_or_404(
        Attendance.objects.filter(enrollment__course__teacher=request.user.teacher_profile).select_related('enrollment__course'),
        pk=attendance_id,
    )
    form = AttendanceEditForm(request.POST or None, instance=record)
    if request.method == 'POST':
        duplicate_message = 'An attendance record already exists for this enrollment on that date.'

        def has_duplicate_date():
            try:
                duplicate_date = date.fromisoformat(request.POST.get('date', ''))
            except (TypeError, ValueError):
                return False
            return Attendance.objects.filter(
                enrollment=record.enrollment, date=duplicate_date
            ).exclude(pk=record.pk).exists()

        if form.is_valid():
            updated = form.save(commit=False)
            updated.recorded_by = request.user.teacher_profile
            try:
                # Keep the validation and write together; the unique constraint remains
                # the final guard if another request inserts the same date concurrently.
                with transaction.atomic():
                    updated.full_clean()
                    updated.save()
            except IntegrityError:
                form.add_error(None, duplicate_message)
            except ValidationError as error:
                form.add_error(None, duplicate_message if has_duplicate_date() else error)
            else:
                messages.success(request, 'Attendance was updated.')
                return redirect('attendance:history', course_id=record.enrollment.course_id)
        else:
            # ModelForm constraint validation catches ordinary duplicates. Replace its
            # generic constraint message with an actionable explanation for the teacher.
            if has_duplicate_date():
                form.add_error(None, duplicate_message)
    return render(request, 'attendance/edit.html', {'form': form, 'record': record})


@roles_required(User.Role.STUDENT)
def my_attendance(request):
    # Never trust a student ID from the request: derive the profile from the session.
    profile = request.user.student_profile
    # A requested course filter narrows this already-private queryset; it cannot broaden it.
    records = Attendance.objects.filter(enrollment__student=profile).select_related('enrollment__course')
    course_id = request.GET.get('course')
    course_error = None
    courses = Course.objects.filter(enrollments__student=profile).distinct()
    if course_id:
        if not course_id.isdecimal() or not courses.filter(pk=course_id).exists():
            records = records.none()
            course_error = 'Choose one of your enrolled courses.'
        else:
            records = records.filter(enrollment__course_id=int(course_id))
    return render(request, 'attendance/student_history.html', {'records': records, 'courses': courses, 'selected_course': course_id, 'course_error': course_error})
