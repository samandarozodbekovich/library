from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Email sozlamalarini tekshirish uchun berilgan manzilga sinov xati yuboradi."

    def add_arguments(self, parser):
        parser.add_argument("to", help="Sinov xati boradigan email manzil")

    def handle(self, to, **options):
        if settings.EMAIL_IS_LIVE:
            self.stdout.write(f"Yuboruvchi: {settings.EMAIL_HOST_USER} ({settings.EMAIL_HOST}:{settings.EMAIL_PORT})")
        else:
            self.stdout.write(self.style.WARNING(
                "Gmail sozlanmagan: .env faylida EMAIL_HOST_USER va EMAIL_HOST_PASSWORD bo'sh. "
                "Xat faqat shu terminalga chiqariladi."
            ))
        try:
            send_mail(
                "ZarKitob: sinov xati",
                "Assalomu alaykum!\n\nBu ZarKitob kutubxona tizimidan yuborilgan sinov xati. "
                "Uni olgan bo'lsangiz, email sozlamalari to'g'ri ishlayapti.\n\nZarKitob",
                None,
                [to],
            )
        except Exception as exc:
            hint = ""
            if "535" in str(exc) or "Username and Password not accepted" in str(exc):
                hint = (
                    "\nGmail login/parolni qabul qilmadi. Oddiy Gmail paroli emas, "
                    "https://myaccount.google.com/apppasswords dagi 16 belgili ilova paroli kerak."
                )
            raise CommandError(f"Xat yuborilmadi: {exc}{hint}")
        self.stdout.write(self.style.SUCCESS(f"Sinov xati yuborildi: {to}"))
