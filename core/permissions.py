from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect

def roles_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            profile = getattr(request.user, "profile", None)
            if profile is None or profile.role not in roles:
                messages.error(request, "Your account type does not have permission to access that page.")
                return redirect("dashboard")
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator
