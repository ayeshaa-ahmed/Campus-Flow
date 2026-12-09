from django.shortcuts import render

from accounts.models import User
from accounts.permissions import roles_required


@roles_required(User.Role.TEACHER)
def my_profile(request):
    """Show the signed-in teacher's own profile only."""
    profile = request.user.teacher_profile
    return render(request, 'teacher_dashboard/profile.html', {'profile': profile})
