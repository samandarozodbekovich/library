from datetime import timedelta

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


UNKNOWN_AUTHOR = "Muallif ko'rsatilmagan"


def first_letter_of(text):
    """Nomdagi birinchi harf/raqam (qo'shtirnoq va belgilarsiz), katta harfda."""
    for ch in text or "":
        if ch.isalnum():
            return ch.upper()
    return "#"


class Author(models.Model):
    name = models.CharField("Ism-familiya", max_length=300, unique=True)
    bio = models.TextField("Qisqacha ma'lumot", blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Adib"
        verbose_name_plural = "Adiblar"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Muallif nomi o'zgarsa, kitoblarning qidiruv matnini yangilaymiz
        for book in self.books.all():
            book.save(update_fields=["search_text"])


class Section(models.Model):
    """Fonddagi bo'lim (masalan: darsliklar, sovg'a qilingan adabiyotlar)."""

    name = models.CharField("Bo'lim nomi", max_length=300, unique=True)
    order = models.PositiveSmallIntegerField("Tartib", default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = "Bo'lim"
        verbose_name_plural = "Bo'limlar"

    def __str__(self):
        return self.name


class Book(models.Model):
    title = models.CharField("Nomi", max_length=500)
    author = models.ForeignKey(
        Author, on_delete=models.PROTECT, related_name="books", verbose_name="Adib"
    )
    publication = models.CharField("Nashriyot va nashr yili", max_length=300, blank=True)
    year = models.PositiveSmallIntegerField("Nashr yili", null=True, blank=True)
    language = models.CharField("Tili", max_length=30, blank=True)
    genre = models.CharField("Janr", max_length=100, blank=True)
    description = models.TextField("Tavsif", blank=True)
    total_copies = models.PositiveIntegerField(
        "Jami nusxalar", default=1, validators=[MinValueValidator(1)]
    )
    # SQLite kirill harflarida katta-kichik harfni farqlamay qidira olmaydi,
    # shuning uchun kichik harfdagi nusxasini alohida saqlaymiz.
    search_text = models.TextField(editable=False, default="")
    first_letter = models.CharField(max_length=1, editable=False, default="", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]
        verbose_name = "Kitob"
        verbose_name_plural = "Kitoblar"

    def __str__(self):
        return f"{self.title} — {self.author}"

    def save(self, *args, **kwargs):
        self.search_text = f"{self.title} {self.author.name}".lower()
        self.first_letter = first_letter_of(self.title)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = set(update_fields) | {"search_text", "first_letter"}
        super().save(*args, **kwargs)

    @property
    def cover_tone(self):
        """Muqova rangi (0-7) — har bir kitob uchun doimiy."""
        return (self.pk or 0) % 8

    def active_borrows(self):
        """Kitob hozir qo'lida bo'lgan foydalanuvchilar (berilgan yoki qaytarish so'rovida)."""
        return self.borrows.filter(status__in=Borrow.HOLDING).select_related("user", "user__profile")

    def pending_requests(self):
        return self.borrows.filter(status=Borrow.Status.REQUESTED).select_related("user", "user__profile")

    @property
    def available_copies(self):
        """Kutubxonada hozir qolgan nusxalar soni (so'rov qilinganlar band hisoblanadi)."""
        # Ro'yxat sahifasida annotate qilingan qiymatdan foydalanamiz
        occupied = getattr(self, "occupied_count", None)
        if occupied is None:
            occupied = self.borrows.filter(status__in=Borrow.OCCUPYING).count()
        return max(self.total_copies - occupied, 0)


class BookCopy(models.Model):
    """Kitobning bitta jismoniy nusxasi (inventar daftaridagi bitta qator)."""

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="copies", verbose_name="Kitob")
    section = models.ForeignKey(
        Section, on_delete=models.PROTECT, related_name="copies", verbose_name="Bo'lim", null=True, blank=True
    )
    inventory_number = models.CharField("Inventar raqami", max_length=30, blank=True, db_index=True)
    row_number = models.PositiveIntegerField("Daftardagi №", null=True, blank=True)
    source_row = models.PositiveIntegerField("Excel qatori", null=True, blank=True, editable=False)

    class Meta:
        ordering = ["section__order", "row_number", "pk"]
        verbose_name = "Nusxa"
        verbose_name_plural = "Nusxalar (inventar)"

    def __str__(self):
        return f"Inv. {self.inventory_number or '—'}: {self.book.title}"

    @property
    def choice_label(self):
        """Berish formasidagi ro'yxat uchun qisqa yozuv."""
        parts = [f"Inv. {self.inventory_number or '—'}"]
        if self.row_number:
            parts.append(f"daftar № {self.row_number}")
        if self.section_id:
            parts.append(self.section.name[:45])
        return " · ".join(parts)


def default_due_date():
    return timezone.now() + timedelta(days=settings.BORROW_DAYS)


class Borrow(models.Model):
    """Kitob olish yozuvi. Olish ham, qaytarish ham kutubxonachi tasdig'i bilan amalga oshadi.

    Holatlar oqimi:
        REQUESTED --(kutubxonachi beradi)--> ACTIVE --(user qaytaradi)--> RETURN_REQUESTED
            --(kutubxonachi qabul qiladi)--> RETURNED
        REQUESTED --(rad etish)--> REJECTED,  REQUESTED --(user bekor qiladi)--> CANCELLED
    """

    class Status(models.TextChoices):
        REQUESTED = "requested", "Olish so'rovi"
        ACTIVE = "active", "Foydalanuvchida"
        RETURN_REQUESTED = "return_requested", "Qaytarish so'rovi"
        RETURNED = "returned", "Qaytarilgan"
        REJECTED = "rejected", "Rad etilgan"
        CANCELLED = "cancelled", "Bekor qilingan"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="borrows",
        verbose_name="Foydalanuvchi",
    )
    book = models.ForeignKey(
        Book, on_delete=models.CASCADE, related_name="borrows", verbose_name="Kitob"
    )
    copy = models.ForeignKey(
        BookCopy, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="borrows", verbose_name="Nusxa (inventar raqami)",
    )
    status = models.CharField(
        "Holati", max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True
    )
    requested_at = models.DateTimeField("So'rov vaqti", default=timezone.now)
    borrowed_at = models.DateTimeField("Berilgan vaqt", null=True, blank=True)
    due_date = models.DateTimeField("Qaytarish muddati", null=True, blank=True)
    return_requested_at = models.DateTimeField("Qaytarish so'ralgan vaqt", null=True, blank=True)
    returned_at = models.DateTimeField("Qaytarilgan vaqt", null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="issued_borrows", verbose_name="Bergan kutubxonachi",
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="received_borrows", verbose_name="Qabul qilgan kutubxonachi",
    )
    note = models.CharField("Izoh (rad etish sababi)", max_length=255, blank=True)
    reminder_sent_at = models.DateTimeField("Eslatma yuborilgan", null=True, blank=True, editable=False)
    overdue_notice_sent_at = models.DateTimeField(
        "Muddati o'tgani haqida xabar", null=True, blank=True, editable=False
    )

    # Nusxani band qiladigan holatlar va kitob foydalanuvchi qo'lida bo'lgan holatlar
    OCCUPYING = [Status.REQUESTED, Status.ACTIVE, Status.RETURN_REQUESTED]
    HOLDING = [Status.ACTIVE, Status.RETURN_REQUESTED]

    class Meta:
        ordering = ["-requested_at"]
        verbose_name = "Ijara"
        verbose_name_plural = "Ijaralar"
        constraints = [
            # Bir foydalanuvchi bitta kitobni bir vaqtda ikki marta ololmaydi / so'rolmaydi
            models.UniqueConstraint(
                fields=["user", "book"],
                condition=models.Q(status__in=["requested", "active", "return_requested"]),
                name="unique_open_borrow_per_user_book",
            ),
            # Bitta jismoniy nusxa bir vaqtda faqat bitta odamda bo'ladi
            models.UniqueConstraint(
                fields=["copy"],
                condition=models.Q(status__in=["active", "return_requested"]),
                name="unique_holder_per_copy",
            ),
        ]

    def __str__(self):
        return f"{self.user} → {self.book.title} ({self.get_status_display()})"

    # ---------------------------------------------------------------- holatlar
    @property
    def is_active(self):
        return self.status in self.HOLDING

    @property
    def is_overdue(self):
        return self.is_active and self.due_date is not None and timezone.now() > self.due_date

    def approve(self, librarian, borrowed_at=None, due_date=None, copy=None):
        """Kutubxonachi kitobni beradi: nusxani, olish vaqti va qaytarish muddatini o'zi belgilaydi."""
        self.status = self.Status.ACTIVE
        if copy is not None:
            self.copy = copy
        self.borrowed_at = borrowed_at or timezone.now()
        self.due_date = due_date or default_due_date()
        self.issued_by = librarian
        self.save()

    def reject(self, librarian, note=""):
        self.status = self.Status.REJECTED
        self.issued_by = librarian
        self.note = note[:255]
        self.save()

    def cancel(self):
        self.status = self.Status.CANCELLED
        self.save()

    def request_return(self):
        self.status = self.Status.RETURN_REQUESTED
        self.return_requested_at = timezone.now()
        self.save()

    def confirm_return(self, librarian):
        """Kutubxonachi kitobni qaytarib oldi."""
        self.status = self.Status.RETURNED
        self.returned_at = timezone.now()
        self.received_by = librarian
        self.save()
