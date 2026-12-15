"""Celery fon vazifalari: qaytarish muddati haqida email eslatmalar.

Ikki yo'l bilan ishlaydi:
  1. Kitob berilganda — muddatdan aynan REMINDER_DAYS_BEFORE (1) kun oldinga
     rejalashtirilgan vazifa (ETA) qo'yiladi.
  2. Celery beat har soatda `send_due_reminders_task` ni ishga tushiradi — u zaxira:
     server/Redis o'chib qolgan paytda o'tkazib yuborilgan eslatmalarni ham topadi.
Har bir xat bitta ijara uchun faqat bir marta ketadi.
"""
import logging
from datetime import timedelta
from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from . import reminders

log = logging.getLogger(__name__)


@shared_task(
    bind=True,
    autoretry_for=(SMTPException, OSError),
    retry_backoff=60,          # 1, 2, 4, ... daqiqadan keyin qayta urinish
    retry_backoff_max=60 * 30,
    max_retries=6,
)
def send_reminder_email(self, borrow_id, kind="due_soon"):
    """Bitta foydalanuvchiga eslatma xati (kerak bo'lsa)."""
    sent = reminders.send_one(borrow_id, kind)
    return {"borrow": borrow_id, "kind": kind, "sent": sent}


@shared_task
def send_due_reminders_task():
    """Muddati 1 kun qolgan va o'tgan kitoblarni topib, har biriga alohida vazifa qo'yadi."""
    now = timezone.now()
    due_ids = list(reminders.due_soon_qs(now).values_list("pk", flat=True))
    overdue_ids = list(reminders.overdue_qs(now).values_list("pk", flat=True))
    for pk in overdue_ids:
        send_reminder_email.delay(pk, "overdue")
    for pk in due_ids:
        if pk not in overdue_ids:
            send_reminder_email.delay(pk, "due_soon")
    return {"due_soon": len(due_ids), "overdue": len(overdue_ids)}


def schedule_due_reminder(borrow):
    """Kitob berilganda: eslatmani muddatdan 1 kun oldinga rejalashtiradi.

    Redis ishlamayotgan bo'lsa, kitob berish to'xtab qolmasligi kerak — xato logga yoziladi,
    eslatmani esa keyin Celery beat (har soatlik tekshiruv) yoki panel tugmasi yuboradi.
    """
    if not borrow.due_date or settings.CELERY_TASK_ALWAYS_EAGER or not settings.CELERY_ENABLED:
        return None
    eta = max(borrow.due_date - timedelta(days=settings.REMINDER_DAYS_BEFORE), timezone.now())
    try:
        return send_reminder_email.apply_async((borrow.pk, "due_soon"), eta=eta, retry=False)
    except Exception:
        log.warning("Eslatma rejalashtirilmadi (Redis ishlamayapti?): borrow=%s", borrow.pk, exc_info=True)
        return None
