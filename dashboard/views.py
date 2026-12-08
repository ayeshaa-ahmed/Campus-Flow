from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render

from accounts.models import User
from courses.models import Course, Enrollment
from attendance.models import Attendance


@login_required
def home(request):
    user = request.user
    if user.account_status != User.AccountStatus.APPROVED:
        return render(request, 'accounts/pending.html', status=403)
    if user.role == User.Role.ADMIN:
        return redirect('dashboard:admin')
    if user.role == User.Role.TEACHER:
        return redirect('dashboard:teacher')
    if user.role == User.Role.STUDENT:
        return redirect('dashboard:student')
    return render(request, 'accounts/pending.html', status=403)


@login_required
def admin_dashboard(request):
    if request.user.role != User.Role.ADMIN or not request.user.is_active or request.user.account_status != User.AccountStatus.APPROVED:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    stats = {
        'students': User.objects.filter(role=User.Role.STUDENT).count(),
        'teachers': User.objects.filter(role=User.Role.TEACHER).count(),
        'courses': Course.objects.count(),
        'enrollments': Enrollment.objects.filter(status=Enrollment.Status.ACTIVE).count(),
        'pending': User.objects.filter(account_status=User.AccountStatus.PENDING).count(),
    }
    recent_requests = User.objects.filter(account_status=User.AccountStatus.PENDING).order_by('date_joined')[:5]
    return render(request, 'admin_dashboard/home.html', {'stats': stats, 'recent_requests': recent_requests})


@login_required
def teacher_dashboard(request):
    if request.user.role != User.Role.TEACHER or not request.user.is_active or request.user.account_status != User.AccountStatus.APPROVED:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    courses = Course.objects.filter(teacher=request.user.teacher_profile).annotate(
        active_students=Count('enrollments', filter=Q(enrollments__status=Enrollment.Status.ACTIVE))
    )
    total_students = Enrollment.objects.filter(course__teacher=request.user.teacher_profile, status=Enrollment.Status.ACTIVE).values('student_id').distinct().count()
    return render(request, 'teacher_dashboard/home.html', {'courses': courses, 'total_students': total_students})


@login_required
def student_dashboard(request):
    if request.user.role != User.Role.STUDENT or not request.user.is_active or request.user.account_status != User.AccountStatus.APPROVED:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    # The authenticated user's one-to-one profile is the only source of student data.
    profile = request.user.student_profile
    enrollments = list(profile.enrollments.select_related('course__teacher__user').annotate(
        total_sessions=Count('attendance_records'),
        present_sessions=Count('attendance_records', filter=Q(attendance_records__status=Attendance.Status.PRESENT)),
        absent_sessions=Count('attendance_records', filter=Q(attendance_records__status=Attendance.Status.ABSENT)),
    ))
    for enrollment in enrollments:
        # Attendance Percentage = present recorded sessions / all recorded sessions.
        # A course with no attendance records has a safe 0% result.
        enrollment.attendance_percentage = round(enrollment.present_sessions * 100 / enrollment.total_sessions, 1) if enrollment.total_sessions else 0
    active_enrollments = [enrollment for enrollment in enrollments
                          if enrollment.status == Enrollment.Status.ACTIVE and enrollment.course.is_active]
    historical_enrollments = [enrollment for enrollment in enrollments
                              if enrollment.status != Enrollment.Status.ACTIVE or not enrollment.course.is_active]
    totals = {
        'courses': len(active_enrollments),
        'sessions': sum(enrollment.total_sessions for enrollment in enrollments),
        'present': sum(enrollment.present_sessions for enrollment in enrollments),
        'absent': sum(enrollment.absent_sessions for enrollment in enrollments),
    }
    totals['percentage'] = round(totals['present'] * 100 / totals['sessions'], 1) if totals['sessions'] else 0
    return render(request, 'student_dashboard/home.html', {'profile': profile, 'enrollments': enrollments,
                  'active_enrollments': active_enrollments, 'historical_enrollments': historical_enrollments, 'totals': totals})
