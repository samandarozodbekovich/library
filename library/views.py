from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.permissions import librarian_required

from . import reminders
from .forms import IssueBookForm
from .tasks import schedule_due_reminder
from .models import Author, Book, BookCopy, Borrow, Section

# O'zbek kirill alifbosi tartibi (rus harflari ham qo'shilgan)
CYRILLIC_ORDER = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯЎҚҒҲ"

SORT_OPTIONS = {
    "title": ("Nomi: A → Z", ["title"]),
    "-title": ("Nomi: Z → A", ["-title"]),
    "author": ("Adib: A → Z", ["author__name", "title"]),
    "-author": ("Adib: Z → A", ["-author__name", "title"]),
    "available": ("Avval mavjudlari", ["-available", "title"]),
    "newest": ("Yangi qo'shilganlar", ["-created_at"]),
}


def books_with_counts():
    holding = Count("borrows", filter=Q(borrows__status__in=Borrow.HOLDING))
    occupying = Count("borrows", filter=Q(borrows__status__in=Borrow.OCCUPYING))
    return Book.objects.select_related("author").annotate(
        borrowed_count=holding,
        occupied_count=occupying,
        available=F("total_copies") - occupying,
    )


def _safe_next(request, fallback):
    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect(fallback) if isinstance(fallback, str) else fallback


def book_list(request):
    books = books_with_counts()

    q = request.GET.get("q", "").strip()
    author_id = request.GET.get("author", "").strip()
    section_id = request.GET.get("section", "").strip()
    language = request.GET.get("language", "").strip()
    letter = request.GET.get("letter", "").strip()[:1].upper()
    sort = request.GET.get("sort", "title")
    only_available = request.GET.get("available") == "1"

    if q:
        # Kitob nomi, muallif (kirill/lotin, katta-kichik harfsiz) yoki inventar raqami bo'yicha
        books = books.filter(
            Q(search_text__contains=q.lower())
            | Q(pk__in=BookCopy.objects.filter(inventory_number__iexact=q).values("book"))
        )
    if author_id.isdigit():
        books = books.filter(author_id=int(author_id))
    if section_id.isdigit():
        books = books.filter(pk__in=BookCopy.objects.filter(section_id=int(section_id)).values("book"))
    if language:
        books = books.filter(language=language)
    if letter:
        books = books.filter(first_letter=letter)
    if only_available:
        books = books.filter(available__gt=0)
    if sort not in SORT_OPTIONS:
        sort = "title"
    books = books.order_by(*SORT_OPTIONS[sort][1])

    page = Paginator(books, 24).get_page(request.GET.get("page"))

    all_letters = set(Book.objects.values_list("first_letter", flat=True)) - {"", "#"}
    latin = sorted(ch for ch in all_letters if ch.isascii() and ch.isalpha())
    cyrillic = sorted(
        (ch for ch in all_letters if not ch.isascii()),
        key=lambda ch: (CYRILLIC_ORDER.find(ch) if ch in CYRILLIC_ORDER else 1000 + ord(ch)),
    )
    digits = sorted(ch for ch in all_letters if ch.isdigit())

    # Sahifalash havolalari uchun joriy filtrlarni saqlaymiz
    params = request.GET.copy()
    params.pop("page", None)
    letter_params = params.copy()
    letter_params.pop("letter", None)

    context = {
        "page": page,
        "authors": Author.objects.annotate(book_count=Count("books")).filter(book_count__gt=0),
        "letter_groups": [g for g in (latin, cyrillic, digits) if g],
        "sections": Section.objects.all(),
        "languages": sorted(set(Book.objects.exclude(language="").values_list("language", flat=True))),
        "selected_section": section_id,
        "selected_language": language,
        "sort_options": [(key, label) for key, (label, _) in SORT_OPTIONS.items()],
        "q": q,
        "selected_author": author_id,
        "selected_letter": letter,
        "selected_sort": sort,
        "only_available": only_available,
        "querystring": params.urlencode(),
        "letter_qs": letter_params.urlencode(),
        "total_found": page.paginator.count,
        "active_filters": sum(bool(x) for x in (author_id, section_id, language, only_available)),
        "stats": {
            "books": Book.objects.count(),
            "copies": Book.objects.aggregate(s=Sum("total_copies"))["s"] or 0,
            "authors": Author.objects.count(),
            "borrowed": Borrow.objects.filter(status__in=Borrow.HOLDING).count(),
        },
    }
    return render(request, "library/book_list.html", context)


def book_detail(request, pk):
    book = get_object_or_404(books_with_counts(), pk=pk)
    holders = list(book.active_borrows().select_related("copy").order_by("due_date"))
    my_borrow = None
    if request.user.is_authenticated:
        my_borrow = (
            book.borrows.select_related("copy").filter(user=request.user, status__in=Borrow.OCCUPYING).first()
        )
    # Har bir inventar nusxasi hozir kimda ekanini belgilaymiz
    holder_by_copy = {b.copy_id: b for b in holders if b.copy_id}
    copies = list(book.copies.select_related("section"))
    for c in copies:
        c.holder = holder_by_copy.get(c.pk)
    return render(
        request,
        "library/book_detail.html",
        {
            "book": book,
            "holders": holders,
            "pending_requests": book.pending_requests().order_by("requested_at"),
            "my_borrow": my_borrow,
            "copies": copies,
            "held_copies": len(holder_by_copy),
        },
    )


# ===================================================================== Foydalanuvchi


@login_required
@require_POST
def borrow_book(request, pk):
    """Kitob olish so'rovi. Kitob kutubxonachi tasdiqlagandan keyin beriladi."""
    try:
        with transaction.atomic():
            # Bir vaqtda ikki kishi oxirgi nusxani so'ramasligi uchun qatorni bloklaymiz
            book = get_object_or_404(Book.objects.select_for_update(), pk=pk)
            if book.borrows.filter(user=request.user, status__in=Borrow.OCCUPYING).exists():
                messages.warning(request, "Bu kitob bo'yicha sizda ochiq so'rov yoki olingan kitob bor.")
            elif book.available_copies <= 0:
                messages.error(
                    request,
                    "Afsuski, bu kitob kutubxonada qolmagan. Quyida uni kimlar olganini ko'rishingiz mumkin.",
                )
            else:
                Borrow.objects.create(user=request.user, book=book)
                messages.success(
                    request,
                    f"«{book.title}» uchun so'rov yuborildi. Kutubxonachi tasdiqlagach, kitobni olasiz.",
                )
    except IntegrityError:
        messages.warning(request, "Bu kitob bo'yicha sizda ochiq so'rov bor.")
    return redirect("library:book_detail", pk=pk)


@login_required
@require_POST
def cancel_request(request, pk):
    borrow = get_object_or_404(
        Borrow, book_id=pk, user=request.user, status=Borrow.Status.REQUESTED
    )
    borrow.cancel()
    messages.info(request, f"«{borrow.book.title}» bo'yicha so'rov bekor qilindi.")
    return _safe_next(request, redirect("library:book_detail", pk=pk))


@login_required
@require_POST
def return_book(request, pk):
    """Qaytarish so'rovi. Kutubxonachi kitobni qabul qilib tasdiqlaydi."""
    borrow = get_object_or_404(
        Borrow, book_id=pk, user=request.user, status=Borrow.Status.ACTIVE
    )
    borrow.request_return()
    messages.success(
        request,
        f"«{borrow.book.title}» bo'yicha qaytarish so'rovi yuborildi. Kitobni kutubxonachiga topshiring.",
    )
    return _safe_next(request, redirect("library:book_detail", pk=pk))


@login_required
def my_books(request):
    borrows = request.user.borrows.select_related("book", "book__author", "issued_by", "received_by", "copy")
    return render(
        request,
        "library/my_books.html",
        {
            "requested": borrows.filter(status=Borrow.Status.REQUESTED).order_by("requested_at"),
            "active": borrows.filter(status__in=Borrow.HOLDING).order_by("due_date"),
            "history": borrows.filter(
                status__in=[Borrow.Status.RETURNED, Borrow.Status.REJECTED, Borrow.Status.CANCELLED]
            )[:30],
        },
    )


# ===================================================================== Kutubxonachi


@librarian_required
def librarian_dashboard(request):
    base = Borrow.objects.select_related("book", "book__author", "user", "user__profile", "copy")
    tab = request.GET.get("tab", "requests")
    q = request.GET.get("q", "").strip().lower()

    def search(qs):
        if not q:
            return qs
        return qs.filter(
            Q(book__search_text__contains=q)
            | Q(user__username__icontains=q)
            | Q(user__first_name__icontains=q)
            | Q(user__last_name__icontains=q)
            | Q(user__profile__group__icontains=q)
            | Q(copy__inventory_number=q)
        )

    requests_qs = search(base.filter(status=Borrow.Status.REQUESTED)).order_by("requested_at")
    returns_qs = search(base.filter(status=Borrow.Status.RETURN_REQUESTED)).order_by("return_requested_at")
    active_qs = search(base.filter(status=Borrow.Status.ACTIVE)).order_by("due_date")
    history_qs = search(
        base.filter(status__in=[Borrow.Status.RETURNED, Borrow.Status.REJECTED]).select_related(
            "issued_by", "received_by"
        )
    ).order_by("-requested_at")[:50]
    overdue_count = base.filter(status__in=Borrow.HOLDING, due_date__lt=timezone.now()).count()

    return render(
        request,
        "library/librarian_dashboard.html",
        {
            "tab": tab,
            "borrow_days": settings.BORROW_DAYS,
            "q": request.GET.get("q", "").strip(),
            "requests": requests_qs,
            "returns": returns_qs,
            "active": active_qs,
            "history": history_qs,
            "counts": {
                "requests": requests_qs.count(),
                "returns": returns_qs.count(),
                "active": active_qs.count(),
                "overdue": overdue_count,
            },
            "reminders_pending": reminders.due_soon_qs().count() + reminders.overdue_qs().count(),
            "reminder_days": settings.REMINDER_DAYS_BEFORE,
            "email_live": settings.EMAIL_IS_LIVE,
        },
    )


@librarian_required
@require_POST
def librarian_send_reminders(request):
    """Muddati yaqinlashgan / o'tgan kitoblar uchun eslatmalarni hozir yuborish."""
    r = reminders.send_due_reminders()
    if r.sent:
        messages.success(
            request,
            f"Eslatmalar yuborildi: muddati yaqinlashgan — {r.due_soon} ta, muddati o'tgan — {r.overdue} ta.",
        )
    elif not r.failed:
        messages.info(request, "Yuboriladigan yangi eslatma yo'q.")
    if r.failed:
        messages.error(request, f"{len(r.failed)} ta xat yuborilmadi. Email sozlamalarini tekshiring.")
    if r.skipped_no_email:
        messages.warning(request, f"{r.skipped_no_email} ta foydalanuvchining emaili yo'q.")
    return _safe_next(request, reverse("library:librarian"))


def _librarian_action(request, pk, expected_status):
    with transaction.atomic():
        borrow = get_object_or_404(Borrow.objects.select_for_update().select_related("book"), pk=pk)
        if borrow.status != expected_status:
            messages.warning(request, "Bu so'rov allaqachon ko'rib chiqilgan.")
            return None
        return borrow


@librarian_required
def librarian_approve(request, pk):
    """Kitobni berish: kutubxonachi user ma'lumotlarini ko'radi, olish vaqti va muddatni belgilaydi."""
    borrow = get_object_or_404(
        Borrow.objects.select_related("book", "book__author", "user", "user__profile"), pk=pk
    )
    if borrow.status != Borrow.Status.REQUESTED:
        messages.warning(request, "Bu so'rov allaqachon ko'rib chiqilgan.")
        return redirect("library:librarian")

    form = IssueBookForm(request.POST or None, book=borrow.book)
    if request.method == "POST" and form.is_valid():
        copy = form.cleaned_data.get("copy")
        try:
            with transaction.atomic():
                locked = _librarian_action(request, pk, Borrow.Status.REQUESTED)
                if locked:
                    if copy and Borrow.objects.select_for_update().filter(
                        copy=copy, status__in=Borrow.HOLDING
                    ).exists():
                        raise IntegrityError("copy taken")
                    locked.approve(request.user, form.cleaned_data["borrowed_at"], form.due_datetime, copy)
                    # Muddatdan 1 kun oldin email eslatma (Celery + Redis) — tranzaksiya tugagach
                    transaction.on_commit(lambda b=locked: schedule_due_reminder(b))
                    inv = f" (inv. {copy.inventory_number})" if copy else ""
                    messages.success(
                        request,
                        f"«{locked.book.title}»{inv} {locked.user.get_full_name() or locked.user.username} ga berildi. "
                        f"Topshirish muddati: {timezone.localtime(locked.due_date):%d.%m.%Y}",
                    )
        except IntegrityError:
            # Shu payt boshqa kutubxonachi aynan shu nusxani berib ulgurgan
            messages.error(request, "Bu nusxa hozirgina boshqa foydalanuvchiga berildi. Boshqa nusxani tanlang.")
            return redirect("library:librarian_approve", pk=pk)
        return redirect(f"{reverse('library:librarian')}?tab=active")

    member = borrow.user
    member_borrows = member.borrows.select_related("book", "copy")
    holding = member_borrows.filter(status__in=Borrow.HOLDING).order_by("due_date")
    return render(
        request,
        "library/librarian_issue.html",
        {
            "borrow": borrow,
            "member": member,
            "profile": getattr(member, "profile", None),
            "form": form,
            "holding": holding,
            "overdue_count": sum(1 for b in holding if b.is_overdue),
            "returned_count": member_borrows.filter(status=Borrow.Status.RETURNED).count(),
            "late_returns": member_borrows.filter(
                status=Borrow.Status.RETURNED, returned_at__gt=F("due_date")
            ).count(),
            "borrow_days": settings.BORROW_DAYS,
        },
    )


@librarian_required
@require_POST
def librarian_reject(request, pk):
    with transaction.atomic():
        borrow = _librarian_action(request, pk, Borrow.Status.REQUESTED)
        if borrow:
            borrow.reject(request.user, request.POST.get("note", "").strip())
            messages.info(request, f"«{borrow.book.title}» bo'yicha so'rov rad etildi.")
    return _safe_next(request, "library:librarian")


@librarian_required
@require_POST
def librarian_confirm_return(request, pk):
    with transaction.atomic():
        borrow = get_object_or_404(Borrow.objects.select_for_update().select_related("book"), pk=pk)
        # Kutubxonachi foydalanuvchi so'rov yubormagan bo'lsa ham kitobni qabul qila oladi
        if borrow.status not in Borrow.HOLDING:
            messages.warning(request, "Bu kitob allaqachon qaytarilgan.")
        else:
            borrow.confirm_return(request.user)
            messages.success(request, f"«{borrow.book.title}» qaytarib olindi.")
    return _safe_next(request, "library:librarian")
