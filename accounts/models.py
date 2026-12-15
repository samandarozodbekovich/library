import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

MAX_ATTEMPTS = 5


def normalize_phone(value):
    """'+998 90 123-45-67', '90 123 45 67' kabi yozuvlarni '+998901234567' ko'rinishiga keltiradi."""
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) != 12 or not digits.startswith("998"):
        raise ValidationError("Telefon raqam +998 XX XXX XX XX ko'rinishida bo'lishi kerak.")
    return "+" + digits


class Profile(models.Model):
    class Role(models.TextChoices):
        STUDENT = "student", "O'quvchi"
        TEACHER = "teacher", "O'qituvchi"
        LIBRARIAN = "librarian", "Kutubxonachi"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField("Rol", max_length=10, choices=Role.choices, default=Role.STUDENT)
    # Kutubxonachi rolini admin tasdiqlaydi; boshqa rollar uchun avtomatik True
    is_approved = models.BooleanField(
        "Rol tasdiqlangan", default=True, help_text="Kutubxonachi rolini admin tasdiqlashi kerak"
    )
    approved_at = models.DateTimeField("Tasdiqlangan vaqt", null=True, blank=True)
    group = models.CharField(
        "Guruh", max_length=50, blank=True, help_text="Faqat o'quvchilar uchun"
    )
    phone = models.CharField("Telefon raqam", max_length=13, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Profil"
        verbose_name_plural = "Profillar"
        constraints = [
            models.UniqueConstraint(
                fields=["phone"],
                condition=~models.Q(phone=""),
                name="unique_profile_phone",
            )
        ]

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_librarian(self):
        """Admin tasdiqlagan kutubxonachi."""
        return self.role == self.Role.LIBRARIAN and self.is_approved

    @property
    def is_pending_librarian(self):
        return self.role == self.Role.LIBRARIAN and not self.is_approved

    @property
    def role_label(self):
        """Masalan: 'O'quvchi, 210-guruh' yoki 'O'qituvchi'."""
        if self.is_student and self.group:
            return f"{self.get_role_display()}, {self.group}"
        if self.is_pending_librarian:
            return "Kutubxonachi (tasdiq kutilmoqda)"
        return self.get_role_display()

    def set_role(self, role):
        """Rolni o'zgartiradi: kutubxonachi bo'lish uchun admin tasdig'i qayta kerak bo'ladi."""
        if role == self.Role.LIBRARIAN and (self.role != role or not self.is_approved):
            self.is_approved = False
            self.approved_at = None
        elif role != self.Role.LIBRARIAN:
            self.is_approved = True
        self.role = role

    def save(self, *args, **kwargs):
        # Admin panelda belgi qo'yilganda tasdiqlangan vaqtni yozib qo'yamiz
        if self.role == self.Role.LIBRARIAN and self.is_approved and self.approved_at is None:
            self.approved_at = timezone.now()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"approved_at"}
        super().save(*args, **kwargs)

    def approve(self):
        self.is_approved = True
        self.approved_at = timezone.now()
        self.save(update_fields=["is_approved", "approved_at"])

    def clean(self):
        if self.is_student and not self.group.strip():
            raise ValidationError({"group": "O'quvchi uchun guruhni kiriting."})
        if not self.is_student:
            self.group = ""


class EmailVerification(models.Model):
    """Ro'yxatdan o'tishda emailga yuborilgan 6 xonali kod."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_verification",
    )
    # Kod admin panelda ko'rinishi uchun ochiq holda saqlanadi
    code = models.CharField("Kod", max_length=6, default="")
    created_at = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "Email tasdiqlash kodi"
        verbose_name_plural = "Email tasdiqlash kodlari"

    def __str__(self):
        return f"{self.user.email} uchun kod"

    @staticmethod
    def generate_code():
        return f"{secrets.randbelow(1_000_000):06d}"

    def set_code(self, code):
        self.code = code
        self.created_at = timezone.now()
        self.attempts = 0

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_locked(self):
        return self.attempts >= MAX_ATTEMPTS

    def check_code(self, code):
        """Kodni tekshiradi va urinishlar sonini oshiradi."""
        self.attempts += 1
        self.save(update_fields=["attempts"])
        return secrets.compare_digest(code, self.code)

    @property
    def expires_at(self):
        return self.created_at + timedelta(minutes=settings.VERIFICATION_CODE_TTL_MINUTES)
