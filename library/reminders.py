"""Qaytarish muddati haqida email eslatmalari.

Ikki xil xat bor:
  * muddat yaqinlashdi — muddatga REMINDER_DAYS_BEFORE kun (yoki kamroq) qolganda, bir marta;
  * muddat o'tdi — muddat o'tib ketgan kitob uchun, bir marta.

Har bir xat yuborilgach, Borrow da vaqti belgilanadi, shuning uchun buyruqni
istalgancha qayta ishga tushirish mumkin: bir xil xat ikki marta ketmaydi.
"""
import logging
from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from .models import Borrow

log = logging.getLogger(__name__)


@dataclass
class ReminderResult:
    due_soon: int = 0
    overdue: int = 0
    skipped_no_email: int = 0
    failed: list = field(default_factory=list)

    @property
    def sent(self):
        return self.due_soon + self.overdue


def _base_qs():
    # Faqat hali qaytarilmagan va qaytarish so'rovi yuborilmagan kitoblar:
    # "qaytarish so'rovi" yuborgan user kitobni allaqachon topshirmoqda.
    # Emaili yo'q foydalanuvchilarga xat yuborib bo'lmaydi — ularni hisobga olmaymiz.
    return (
        Borrow.objects.select_related("user", "book", "book__author", "copy")
        .filter(status=Borrow.Status.ACTIVE, due_date__isnull=False)
        .exclude(user__email="")
    )


def due_soon_qs(now=None):
    now = now or timezone.now()
    limit = now + timedelta(days=settings.REMINDER_DAYS_BEFORE)
    return _base_qs().filter(due_date__gte=now, due_date__lte=limit, reminder_sent_at__isnull=True)


def overdue_qs(now=None):
    now = now or timezone.now()
    return _base_qs().filter(due_date__lt=now, overdue_notice_sent_at__isnull=True)


def _days_word(delta_days):
    if delta_days <= 0:
        return "bugun"
    if delta_days == 1:
        return "ertaga"
    return f"{delta_days} kundan keyin"


def _compose(borrow, kind, now):
    user = borrow.user
    name = user.get_full_name() or user.username
    due_local = timezone.localtime(borrow.due_date)
    title = borrow.book.title
    inv = f"\nInventar raqami: {borrow.copy.inventory_number}" if borrow.copy and borrow.copy.inventory_number else ""
    link = settings.SITE_URL.rstrip("/") + reverse("library:my_books")

    if kind == "due_soon":
        days = (due_local.date() - timezone.localtime(now).date()).days
        subject = f"ZarKitob: «{title[:60]}» kitobini qaytarish muddati yaqinlashdi"
        lead = (
            f"«{title}» kitobini qaytarish muddati {_days_word(days)} — "
            f"{due_local:%d.%m.%Y} kuni tugaydi."
        )
        tail = "Iltimos, kitobni o'z vaqtida kutubxonaga topshiring."
    else:
        days = (timezone.localtime(now).date() - due_local.date()).days
        subject = f"ZarKitob: «{title[:60]}» kitobini qaytarish muddati o'tdi"
        lead = (
            f"«{title}» kitobini qaytarish muddati {due_local:%d.%m.%Y} kuni tugagan"
            + (f" ({days} kun oldin)." if days > 0 else ".")
        )
        tail = "Iltimos, kitobni imkon qadar tezroq kutubxonaga topshiring — uni boshqa o'quvchilar ham kutmoqda."

    body = (
        f"Assalomu alaykum, {name}!\n\n"
        f"{lead}\n\n"
        f"Kitob: {title}\n"
        f"Muallif: {borrow.book.author.name}{inv}\n"
        f"Olingan sana: {timezone.localtime(borrow.borrowed_at):%d.%m.%Y}\n"
        f"Qaytarish muddati: {due_local:%d.%m.%Y}\n\n"
        f"{tail}\n"
        f"Kitobni qaytarish uchun saytda «Qaytarish» tugmasini bosing: {link}\n\n"
        f"Hurmat bilan,\nZarKitob kutubxonasi"
    )
    return subject, body


def send_due_reminders(now=None, dry_run=False):
    """Eslatmalarni yuboradi va natijani qaytaradi."""
    now = now or timezone.now()
    result = ReminderResult()
    # Avval muddati o'tganlar: ularga "yaqinlashdi" xati endi kerak emas
    jobs = [("overdue", b) for b in overdue_qs(now)] + [("due_soon", b) for b in due_soon_qs(now)]

    for kind, borrow in jobs:
        if not borrow.user.email:
            result.skipped_no_email += 1
            continue
        if dry_run:
            setattr(result, kind, getattr(result, kind) + 1)
            continue
        try:
            deliver(borrow, kind, now)
        except Exception as exc:  # SMTP xatosi bitta xat uchun hammasini to'xtatmasin
            log.exception("Eslatma yuborilmadi: borrow=%s", borrow.pk)
            result.failed.append((borrow, str(exc)))
            continue
        setattr(result, kind, getattr(result, kind) + 1)
    return result


def deliver(borrow, kind, now):
    """Bitta xatni yuboradi va yuborilganini belgilaydi. SMTP xatosi chaqiruvchiga qaytadi."""
    subject, body = _compose(borrow, kind, now)
    send_mail(subject, body, None, [borrow.user.email])
    if kind == "overdue":
        # Muddati o'tgan bo'lsa, "yaqinlashdi" xatini ham yuborilgan deb belgilaymiz
        Borrow.objects.filter(pk=borrow.pk).update(
            overdue_notice_sent_at=now, reminder_sent_at=borrow.reminder_sent_at or now
        )
    else:
        Borrow.objects.filter(pk=borrow.pk).update(reminder_sent_at=now)


def send_one(borrow_id, kind, now=None):
    """Celery vazifasi uchun: bitta ijara bo'yicha xatni, agar hali kerak bo'lsa, yuboradi.

    Vazifa kechikib yoki ikki marta kelishi mumkin (masalan, kitob allaqachon qaytarilgan,
    muddat o'zgargan yoki xat yuborib bo'lingan) — shuning uchun shartlar qayta tekshiriladi.
    Qaytaradi: xat yuborildimi (True/False).
    """
    now = now or timezone.now()
    qs = overdue_qs(now) if kind == "overdue" else due_soon_qs(now)
    borrow = qs.filter(pk=borrow_id).first()
    if borrow is None:
        return False
    deliver(borrow, kind, now)
    return True
