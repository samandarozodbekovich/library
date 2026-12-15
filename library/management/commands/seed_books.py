from django.core.management.base import BaseCommand

from library.models import Author, Book

BOOKS = [
    # (adib, nomi, janr, yil, nusxa)
    ("Abdulla Qodiriy", "O'tkan kunlar", "Roman", 1926, 3),
    ("Abdulla Qodiriy", "Mehrobdan chayon", "Roman", 1929, 2),
    ("Cho'lpon", "Kecha va kunduz", "Roman", 1936, 2),
    ("Abdulla Qahhor", "Sarob", "Roman", 1937, 1),
    ("Abdulla Qahhor", "O'tmishdan ertaklar", "Qissa", 1965, 2),
    ("O'tkir Hoshimov", "Dunyoning ishlari", "Qissa", 1982, 3),
    ("O'tkir Hoshimov", "Ikki eshik orasi", "Roman", 1986, 1),
    ("Tohir Malik", "Shaytanat", "Roman", 1994, 2),
    ("G'afur G'ulom", "Shum bola", "Qissa", 1936, 2),
    ("Said Ahmad", "Ufq", "Roman", 1964, 1),
    ("Pirimqul Qodirov", "Yulduzli tunlar", "Tarixiy roman", 1978, 2),
    ("Erkin Vohidov", "Ruhlar isyoni", "Doston", 1980, 1),
    ("Alisher Navoiy", "Xamsa", "Doston", 1485, 1),
    ("Alisher Navoiy", "Mahbub ul-qulub", "Nasr", 1500, 2),
    ("Zahiriddin Muhammad Bobur", "Boburnoma", "Memuar", 1530, 2),
    ("Lev Tolstoy", "Urush va tinchlik", "Roman", 1869, 1),
    ("Fyodor Dostoyevskiy", "Jinoyat va jazo", "Roman", 1866, 2),
    ("Chingiz Aytmatov", "Asrga tatigulik kun", "Roman", 1980, 1),
    ("Chingiz Aytmatov", "Jamila", "Qissa", 1958, 2),
    ("Paulo Coelho", "Alkimyogar", "Roman", 1988, 3),
]


class Command(BaseCommand):
    help = "Kutubxonaga namuna kitoblar qo'shadi"

    def handle(self, *args, **options):
        created = 0
        for author_name, title, genre, year, copies in BOOKS:
            author, _ = Author.objects.get_or_create(name=author_name)
            _, is_new = Book.objects.get_or_create(
                title=title,
                author=author,
                defaults={"genre": genre, "year": year, "total_copies": copies},
            )
            created += is_new
        self.stdout.write(self.style.SUCCESS(f"{created} ta yangi kitob qo'shildi."))
