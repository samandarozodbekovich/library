from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect


def is_librarian(user):
    """Tasdiqlangan kutubxonachi yoki admin xodim."""
    if not user.is_authenticated:
        return False
    if user.is_staff:
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.is_librarian)


def librarian_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not is_librarian(request.user):
            messages.error(request, "Bu sahifa faqat tasdiqlangan kutubxonachilar uchun.")
            return redirect("library:book_list")
        return view(request, *args, **kwargs)

    return wrapper
