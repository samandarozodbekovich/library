from django.conf import settings
from django.core.management.base import BaseCommand

from library.reminders import send_due_reminders


class Command(BaseCommand):
    help = (
        "Qaytarish muddati yaqinlashgan va o'tib ketgan kitoblar uchun foydalanuvchilarga email eslatma "
        "yuboradi. Har bir xat bir marta ketadi, shuning uchun buyruqni kuniga bir necha marta "
        "ishga tushirish xavfsiz."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Yubormasdan, nechta xat ketishini ko'rsatadi")

    def handle(self, *args, dry_run=False, **options):
        r = send_due_reminders(dry_run=dry_run)
        prefix = "[sinov] " if dry_run else ""
        self.stdout.write(
            f"{prefix}Muddat yaqinlashgani haqida: {r.due_soon} ta, "
            f"muddati o'tgani haqida: {r.overdue} ta "
            f"(eslatma muddatdan {settings.REMINDER_DAYS_BEFORE} kun oldin)."
        )
        if r.skipped_no_email:
            self.stdout.write(self.style.WARNING(f"Emaili yo'q foydalanuvchilar: {r.skipped_no_email} ta"))
        for borrow, err in r.failed:
            self.stderr.write(self.style.ERROR(f"Yuborilmadi: {borrow.user.email} — {err}"))
        if not r.failed:
            self.stdout.write(self.style.SUCCESS("Tayyor."))
