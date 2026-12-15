from .permissions import is_librarian


def roles(request):
    """Shablonlarda: is_librarian va kutubxonachi uchun kutilayotgan so'rovlar soni."""
    user = request.user
    if not is_librarian(user):
        return {"is_librarian": False}
    from library.models import Borrow

    pending = Borrow.objects.filter(
        status__in=[Borrow.Status.REQUESTED, Borrow.Status.RETURN_REQUESTED]
    ).count()
    return {"is_librarian": True, "librarian_pending_count": pending}
