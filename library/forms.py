from datetime import datetime, time, timedelta

from django import forms
from django.conf import settings
from django.utils import timezone

from .models import BookCopy, Borrow


def free_copies_of(book):
    """Kitobning hozir kutubxonada turgan (hech kimga berilmagan) nusxalari."""
    held = Borrow.objects.filter(copy__isnull=False, status__in=Borrow.HOLDING).values("copy_id")
    return book.copies.select_related("section").exclude(pk__in=held)


class CopyChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.choice_label


class IssueBookForm(forms.Form):
    """Kutubxonachi kitobni berishda nusxani (inventar raqami), olish vaqti va muddatini belgilaydi."""

    copy = CopyChoiceField(
        label="Nusxa (inventar raqami)",
        queryset=BookCopy.objects.none(),
        empty_label=None,
        help_text="Faqat hozir kutubxonada turgan nusxalar ko'rsatiladi.",
    )
    borrowed_at = forms.DateTimeField(
        label="Kitobni olish vaqti",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
    )
    due_date = forms.DateField(
        label="Topshirish (qaytarish) muddati",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        input_formats=["%Y-%m-%d"],
        help_text="Shu kun oxirigacha qaytarishi kerak.",
    )

    def __init__(self, *args, book=None, **kwargs):
        if not args or args[0] is None:
            now = timezone.localtime().replace(second=0, microsecond=0)
            kwargs.setdefault(
                "initial",
                {"borrowed_at": now, "due_date": (now + timedelta(days=settings.BORROW_DAYS)).date()},
            )
        super().__init__(*args, **kwargs)
        self.free_copies = free_copies_of(book) if book is not None else BookCopy.objects.none()
        field = self.fields["copy"]
        field.queryset = self.free_copies
        if book is not None and not book.copies.exists():
            # Inventar raqamlari kiritilmagan kitob (masalan, admin qo'lda qo'shgan) — nusxa ixtiyoriy
            field.required = False
            field.empty_label = "— inventar raqami yo'q —"
            field.help_text = "Bu kitobga inventar raqamlari kiritilmagan."
        elif not self.free_copies.exists():
            field.help_text = "Bo'sh nusxa qolmagan: hamma nusxalar foydalanuvchilarda."

    def clean_borrowed_at(self):
        value = self.cleaned_data["borrowed_at"]
        if value > timezone.now() + timedelta(days=30):
            raise forms.ValidationError("Olish vaqti juda uzoq kelajakda.")
        return value

    def clean(self):
        cleaned = super().clean()
        borrowed_at, due = cleaned.get("borrowed_at"), cleaned.get("due_date")
        if borrowed_at and due:
            if due < timezone.localtime(borrowed_at).date():
                self.add_error("due_date", "Topshirish muddati olish sanasidan oldin bo'lishi mumkin emas.")
            elif due > timezone.localtime(borrowed_at).date() + timedelta(days=365):
                self.add_error("due_date", "Muddat 1 yildan oshmasligi kerak.")
        return cleaned

    @property
    def due_datetime(self):
        """Tanlangan kunning oxiri (23:59), mahalliy vaqt bilan."""
        due = self.cleaned_data["due_date"]
        return timezone.make_aware(datetime.combine(due, time(23, 59)))
