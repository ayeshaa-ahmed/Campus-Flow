from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import render

from accounts.models import User
from courses.models import Course, Enrollment


@login_required
def admin_dashboard(request):
    user = request.user
    if (
        user.role != User.Role.ADMIN
        or not user.is_active
        or user.account_status != User.AccountStatus.APPROVED
    ):
        raise PermissionDenied

    stats = {
        'students': User.objects.filter(role=User.Role.STUDENT).count(),
        'teachers': User.objects.filter(role=User.Role.TEACHER).count(),
        'courses': Course.objects.count(),
        'enrollments': Enrollment.objects.filter(status=Enrollment.Status.ACTIVE).count(),
        'pending': User.objects.filter(account_status=User.AccountStatus.PENDING).count(),
    }
    recent_requests = User.objects.filter(
        account_status=User.AccountStatus.PENDING
    ).order_by('date_joined')[:5]

    return render(
        request,
        'admin_dashboard/home.html',
        {'stats': stats, 'recent_requests': recent_requests},
    )
