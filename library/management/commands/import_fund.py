"""Excel inventar daftaridan kitoblarni bazaga yuklaydi.

Foydalanish:
    python manage.py import_fund "C:\\yo'l\\YANGI UMUMIY FOND.xlsx" --sheet 2

Varaq ustunlari: №, Inventar raqami, Nomi, Muallifi, Nashriyot/yil, Narxi, Tili.
Narx ustuni ataylab o'qilmaydi va bazaga yozilmaydi.
Har bir qator — bitta jismoniy nusxa. Nomi, muallifi, nashri va tili bir xil
qatorlar bitta kitobga birlashtiriladi, nusxalar soni hisoblanadi.
"""
import re
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count

from library.models import UNKNOWN_AUTHOR, Author, Book, BookCopy, Section

# Ustun indekslari (0 dan). 5-indeks — narx, ishlatilmaydi.
COL_NO, COL_INV, COL_TITLE, COL_AUTHOR, COL_PUB, COL_PRICE, COL_LANG = range(7)

YEAR_RE = re.compile(r"(1[89]\d\d|20\d\d)")

LANGUAGES = [
    (("ўзбек", "узбек", "o'zbek", "o`zbek", "oʻzbek", "uzbek", "ozbek"), "O'zbek"),
    (("рус", "rus", "pyc"), "Rus"),
    (("инглиз", "ingliz", "english", "англ"), "Ingliz"),
    (("немис", "nemis"), "Nemis"),
    (("қорақалпоқ", "qoraqalpoq"), "Qoraqalpoq"),
]


def clean(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


def normalize_language(value):
    text = clean(value).lower()
    if not text:
        return ""
    for prefixes, label in LANGUAGES:
        if text.startswith(prefixes):
            return label
    return clean(value).capitalize()


def is_empty(value):
    return clean(value) == ""


class Command(BaseCommand):
    help = "Excel inventar daftaridagi kitoblarni bazaga yuklaydi (narxsiz)."

    def add_arguments(self, parser):
        parser.add_argument("path", help="Excel (.xlsx) fayl yo'li")
        parser.add_argument("--sheet", default="2", help="Varaq nomi yoki tartib raqami (1 dan). Standart: 2")
        parser.add_argument(
            "--replace",
            action="store_true",
            help="Avval yuklangan nusxalarni o'chirib, qaytadan yuklash",
        )
        parser.add_argument(
            "--remove-demo",
            action="store_true",
            help="Nusxasi ham, ijara tarixi ham yo'q namuna kitoblarni o'chirish",
        )
        parser.add_argument("--dry-run", action="store_true", help="Faqat tahlil, bazaga yozmaslik")

    # ------------------------------------------------------------------ o'qish
    def load_rows(self, path, sheet):
        try:
            import openpyxl
        except ImportError as exc:
            raise CommandError("openpyxl kerak: pip install openpyxl") from exc
        try:
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        except FileNotFoundError as exc:
            raise CommandError(f"Fayl topilmadi: {path}") from exc
        if sheet in wb.sheetnames:
            ws = wb[sheet]
        elif sheet.isdigit() and 1 <= int(sheet) <= len(wb.sheetnames):
            ws = wb.worksheets[int(sheet) - 1]
        else:
            raise CommandError(f"Varaq topilmadi: {sheet}. Mavjud: {wb.sheetnames}")
        self.stdout.write(f"Varaq: {ws.title}")
        rows = [tuple(list(r) + [None] * (7 - len(r)))[:7] for r in ws.iter_rows(values_only=True)]
        wb.close()
        return rows

    def parse(self, rows):
        """Qatorlarni bo'limlar va nusxalarga ajratadi."""
        sections = []  # [(nomi, birinchi qator)]
        records = []
        skipped = []
        current = None

        for excel_row, row in enumerate(rows, start=1):
            texts = [clean(c) for c in row]
            if not any(texts):
                continue
            details_empty = all(is_empty(row[i]) for i in (COL_AUTHOR, COL_PUB, COL_PRICE, COL_LANG))

            # Jadval ustun sarlavhasi (№, Inventar raqami, ...)
            if texts[COL_NO] == "№":
                continue

            # Bo'lim sarlavhasi: faqat bitta uzun matn, qolgan ustunlar bo'sh
            if details_empty:
                inv_text = texts[COL_INV]
                inv_is_text = inv_text and not isinstance(row[COL_INV], (int, float)) and len(inv_text) > 15
                if inv_is_text and not texts[COL_TITLE]:
                    current = inv_text
                    sections.append((current, excel_row))
                    continue
                if not texts[COL_INV] and texts[COL_TITLE] and len(texts[COL_TITLE]) > 15:
                    current = texts[COL_TITLE]
                    sections.append((current, excel_row))
                    continue

            if not texts[COL_TITLE]:
                skipped.append((excel_row, row))
                continue

            if current is None:
                current = "Asosiy fond"
                sections.append((current, excel_row))

            publication = texts[COL_PUB]
            year_match = YEAR_RE.search(publication)
            row_no = row[COL_NO]
            records.append(
                {
                    "excel_row": excel_row,
                    "section": current,
                    "row_number": int(row_no) if isinstance(row_no, (int, float)) else None,
                    "inventory": texts[COL_INV],
                    "title": texts[COL_TITLE],
                    "author": texts[COL_AUTHOR] or UNKNOWN_AUTHOR,
                    "publication": publication,
                    "year": int(year_match.group(1)) if year_match else None,
                    "language": normalize_language(row[COL_LANG]),
                    # row[COL_PRICE] — narx, ataylab olinmaydi
                }
            )
        return sections, records, skipped

    # ------------------------------------------------------------------ asosiy
    def handle(self, *args, **opts):
        rows = self.load_rows(opts["path"], opts["sheet"])
        # Varaqning birinchi qatoridagi umumiy sarlavha birinchi bo'lim nomi bo'ladi
        sections, records, skipped = self.parse(rows)

        books = defaultdict(list)
        for r in records:
            books[(r["title"], r["author"], r["publication"], r["language"])].append(r)

        self.stdout.write(f"Bo'limlar ({len(sections)}):")
        for name, row in sections:
            count = sum(1 for r in records if r["section"] == name)
            self.stdout.write(f"  - [{row}-qator] {name} — {count} nusxa")
        self.stdout.write(f"Nusxalar (qatorlar): {len(records)}")
        self.stdout.write(f"Noyob kitoblar: {len(books)}")
        self.stdout.write(f"Mualliflar: {len({r['author'] for r in records})}")
        self.stdout.write(f"Tashlab ketilgan bo'sh/nomsiz qatorlar: {len(skipped)}")
        for excel_row, row in skipped:
            self.stdout.write(f"    {excel_row}: {row}")

        dup = Counter((r["section"], r["inventory"]) for r in records if r["inventory"])
        dups = [k for k, v in dup.items() if v > 1]
        if dups:
            self.stdout.write(self.style.WARNING(f"Bir bo'limda takrorlangan inventar raqamlar: {len(dups)} ta"))
            for sec, inv in dups[:10]:
                self.stdout.write(f"    {inv} ({sec[:40]}...)")

        too_long = [r for r in records if len(r["title"]) > 500 or len(r["author"]) > 300 or len(r["publication"]) > 300]
        if too_long:
            self.stdout.write(self.style.WARNING(f"Juda uzun maydonlar qisqartiriladi: {len(too_long)} qator"))

        if opts["dry_run"]:
            self.stdout.write(self.style.NOTICE("--dry-run: bazaga hech narsa yozilmadi."))
            return

        with transaction.atomic():
            if BookCopy.objects.exists():
                if not opts["replace"]:
                    raise CommandError(
                        "Bazada allaqachon yuklangan nusxalar bor. Qayta yuklash uchun --replace qo'shing."
                    )
                deleted = BookCopy.objects.all().delete()[0]
                self.stdout.write(f"Eski nusxalar o'chirildi: {deleted}")

            section_objs = {}
            for order, (name, _) in enumerate(sections, start=1):
                obj, _ = Section.objects.update_or_create(name=name[:300], defaults={"order": order})
                section_objs[name] = obj

            authors = {a.name: a for a in Author.objects.all()}
            copies = []
            touched_books = set()
            for (title, author_name, publication, language), recs in books.items():
                author_name = author_name[:300]
                author = authors.get(author_name)
                if author is None:
                    author = Author.objects.create(name=author_name)
                    authors[author_name] = author
                book = Book.objects.filter(
                    title=title[:500], author=author, publication=publication[:300], language=language
                ).first()
                if book is None:
                    book = Book(
                        title=title[:500],
                        author=author,
                        publication=publication[:300],
                        language=language,
                        year=recs[0]["year"],
                    )
                book.total_copies = len(recs)
                book.save()
                touched_books.add(book.pk)
                for r in recs:
                    copies.append(
                        BookCopy(
                            book=book,
                            section=section_objs[r["section"]],
                            inventory_number=r["inventory"][:30],
                            row_number=r["row_number"],
                            source_row=r["excel_row"],
                        )
                    )
            BookCopy.objects.bulk_create(copies, batch_size=1000)

            if opts["remove_demo"]:
                demo = Book.objects.annotate(c=Count("copies"), b=Count("borrows")).filter(c=0, b=0)
                names = list(demo.values_list("title", flat=True))
                demo.delete()
                Author.objects.annotate(c=Count("books")).filter(c=0).delete()
                Section.objects.annotate(c=Count("copies")).filter(c=0).delete()
                self.stdout.write(f"Namuna kitoblar o'chirildi: {len(names)}")
                kept = Book.objects.annotate(c=Count("copies")).filter(c=0)
                if kept.exists():
                    self.stdout.write(
                        self.style.WARNING(
                            "Ijara tarixi borligi uchun qoldirilgan namuna kitoblar: "
                            + ", ".join(kept.values_list("title", flat=True))
                        )
                    )

        self.stdout.write(
            self.style.SUCCESS(f"Tayyor: {len(touched_books)} ta kitob, {len(copies)} ta nusxa yuklandi.")
        )
