from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import roles_required
from courses.forms import CourseForm, EnrollmentForm
from courses.models import Course, Enrollment
from courses.services import activate_enrollment, deactivate_enrollment
from students.models import StudentProfile


@roles_required(User.Role.ADMIN)
def course_list(request):
    query = request.GET.get('q', '').strip()
    courses = Course.objects.select_related('teacher__user').annotate(
        active_enrollment_count=Count('enrollments', filter=Q(enrollments__status=Enrollment.Status.ACTIVE))
    )
    if query:
        courses = courses.filter(Q(code__icontains=query) | Q(title__icontains=query) |
                                 Q(teacher__user__first_name__icontains=query) | Q(teacher__user__last_name__icontains=query))
    return render(request, 'courses/course_list.html', {'courses': courses, 'query': query})


@roles_required(User.Role.ADMIN)
def course_create(request):
    form = CourseForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        course = form.save()
        messages.success(request, f'{course.code} was created.')
        return redirect('courses:detail', course_id=course.pk)
    return render(request, 'courses/course_form.html', {'form': form, 'title': 'Create course'})


@roles_required(User.Role.ADMIN)
def course_edit(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    form = CourseForm(request.POST or None, instance=course)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Course details were saved.')
        return redirect('courses:detail', course_id=course.pk)
    return render(request, 'courses/course_form.html', {'form': form, 'title': f'Edit {course.code}', 'course': course})


@roles_required(User.Role.ADMIN)
def course_detail(request, course_id):
    course = get_object_or_404(Course.objects.select_related('teacher__user'), pk=course_id)
    enrollments = course.enrollments.select_related('student__user').prefetch_related('attendance_records')
    form = EnrollmentForm(request.POST or None, course=course)
    if request.method == 'POST' and form.is_valid():
        try:
            enrollment, created = activate_enrollment(student=form.cleaned_data['student'], course=course)
            messages.success(request, 'Student enrolled.' if created else 'Enrollment reactivated. Historical attendance was preserved.')
            return redirect('courses:detail', course_id=course.pk)
        except ValidationError as error:
            form.add_error(None, error.message)
    return render(request, 'courses/course_detail.html', {'course': course, 'enrollments': enrollments, 'form': form})


@roles_required(User.Role.ADMIN)
@require_POST
def enrollment_toggle(request, enrollment_id):
    enrollment = get_object_or_404(Enrollment.objects.select_related('course'), pk=enrollment_id)
    if enrollment.status == Enrollment.Status.ACTIVE:
        deactivate_enrollment(enrollment)
        messages.info(request, 'Enrollment deactivated. Attendance history remains preserved.')
    else:
        try:
            activate_enrollment(student=enrollment.student, course=enrollment.course)
            messages.success(request, 'Enrollment reactivated. Attendance history remains preserved.')
        except ValidationError as error:
            messages.error(request, error.message)
    return redirect('courses:detail', course_id=enrollment.course_id)


@roles_required(User.Role.ADMIN)
@require_POST
def course_toggle(request, course_id):
    course = get_object_or_404(Course, pk=course_id)
    course.is_active = not course.is_active
    course.save(update_fields=['is_active', 'updated_at'])
    messages.success(request, f'{course.code} was {"activated" if course.is_active else "deactivated"}. Existing enrollments and attendance remain intact.')
    return redirect('courses:detail', course_id=course.pk)
