from django.shortcuts import render

from accounts.models import User
from accounts.permissions import roles_required


@roles_required(User.Role.STUDENT)
def my_profile(request):
    """Show the signed-in student's own profile only."""
    profile = request.user.student_profile
    return render(request, 'student_dashboard/profile.html', {'profile': profile})
