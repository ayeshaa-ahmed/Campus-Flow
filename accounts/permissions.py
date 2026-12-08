from functools import wraps

from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required


def roles_required(*roles):
    # Reusable server-side gate: hiding a menu link alone would not protect a URL or POST.
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            user = request.user
            # Require both an approved active account and one of the allowed roles.
            if not user.is_active or user.account_status != 'approved' or user.role not in roles:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)
        return wrapped
    return decorator
