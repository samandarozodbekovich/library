import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile

from .models import Author, Book, BookCopy, Borrow

User = get_user_model()


class LibraryTests(TestCase):
    def setUp(self):
        self.author = Author.objects.create(name="Abdulla Qodiriy")
        self.book = Book.objects.create(title="O'tkan kunlar", author=self.author, total_copies=1)
        Book.objects.create(title="Mehrobdan chayon", author=self.author, total_copies=2)
        self.ali = User.objects.create_user("ali", "ali@example.com", "Parol12345!", first_name="Ali")
        self.vali = User.objects.create_user("vali", "vali@example.com", "Parol12345!", first_name="Vali")
        Profile.objects.create(user=self.ali, role="student", group="101-guruh")
        self.lib = User.objects.create_user("lib", "lib@example.com", "Parol12345!", first_name="Kutubxonachi")
        Profile.objects.create(user=self.lib, role="librarian", is_approved=True)

    def _request_and_approve(self, user, book):
        self.client.force_login(user)
        self.client.post(reverse("library:borrow", args=[book.pk]))
        borrow = Borrow.objects.get(user=user, book=book, status="requested")
        self.client.force_login(self.lib)
        self.client.post(reverse("library:librarian_approve", args=[borrow.pk]), self.ISSUE_DATA)
        borrow.refresh_from_db()
        return borrow

    ISSUE_DATA = {"borrowed_at": "2026-12-12T10:30", "due_date": "2026-12-20"}

    def test_librarian_sets_dates_and_sees_member_info(self):
        Profile.objects.filter(user=self.ali).update(phone="+998901112233")
        self.client.force_login(self.ali)
        self.client.post(reverse("library:borrow", args=[self.book.pk]))
        borrow = Borrow.objects.get(user=self.ali)
        url = reverse("library:librarian_approve", args=[borrow.pk])

        self.client.force_login(self.lib)
        r = self.client.get(url)
        for text in ("+998901112233", "ali@example.com", "101-guruh", "Ali", "Topshirish"):
            self.assertContains(r, text)

        # Muddat olish sanasidan oldin bo'lsa — rad etiladi
        r = self.client.post(url, {"borrowed_at": "2026-12-12T10:30", "due_date": "2026-12-01"})
        self.assertContains(r, "oldin bo")
        borrow.refresh_from_db()
        self.assertEqual(borrow.status, "requested")

        self.client.post(url, self.ISSUE_DATA)
        borrow.refresh_from_db()
        self.assertEqual(borrow.status, "active")
        local_from = timezone.localtime(borrow.borrowed_at)
        local_due = timezone.localtime(borrow.due_date)
        self.assertEqual((local_from.day, local_from.hour, local_from.minute), (12, 10, 30))
        self.assertEqual((local_due.date().isoformat(), local_due.hour), ("2026-12-20", 23))

    def test_list_search_and_letter_filter(self):
        r = self.client.get(reverse("library:book_list"), {"q": "mehrob"})
        self.assertContains(r, "Mehrobdan chayon")
        self.assertNotContains(r, "O&#x27;tkan kunlar")
        r = self.client.get(reverse("library:book_list"), {"letter": "O"})
        self.assertContains(r, "O&#x27;tkan kunlar")
        self.assertNotContains(r, "Mehrobdan chayon")
        r = self.client.get(reverse("library:book_list"), {"author": self.author.pk, "sort": "-title"})
        self.assertEqual(r.status_code, 200)

    def test_borrow_needs_librarian_approval(self):
        self.client.force_login(self.ali)
        self.client.post(reverse("library:borrow", args=[self.book.pk]))
        borrow = Borrow.objects.get(user=self.ali)
        self.assertEqual(borrow.status, "requested")
        self.assertIsNone(borrow.borrowed_at)
        # So'rov nusxani band qiladi, lekin kitob hali "kimdadir" emas
        self.assertEqual(self.book.available_copies, 0)
        self.assertFalse(self.book.active_borrows().exists())

        # Oddiy foydalanuvchi tasdiqlay olmaydi
        self.client.force_login(self.vali)
        self.client.post(reverse("library:librarian_approve", args=[borrow.pk]), self.ISSUE_DATA)
        borrow.refresh_from_db()
        self.assertEqual(borrow.status, "requested")

        self.client.force_login(self.lib)
        self.client.post(reverse("library:librarian_approve", args=[borrow.pk]), self.ISSUE_DATA)
        borrow.refresh_from_db()
        self.assertEqual(borrow.status, "active")
        self.assertEqual(borrow.issued_by, self.lib)
        self.assertIsNotNone(borrow.due_date)

    def test_holders_shown_when_no_copies_left(self):
        self._request_and_approve(self.ali, self.book)
        self.client.force_login(self.vali)
        r = self.client.post(reverse("library:borrow", args=[self.book.pk]), follow=True)
        self.assertEqual(Borrow.objects.count(), 1)
        self.assertContains(r, "quyidagi foydalanuvchilarda")
        self.assertContains(r, "@ali")
        self.assertContains(r, "O&#x27;quvchi, 101-guruh")

    def test_return_needs_librarian_confirmation(self):
        borrow = self._request_and_approve(self.ali, self.book)
        self.client.force_login(self.ali)
        self.client.post(reverse("library:return", args=[self.book.pk]))
        borrow.refresh_from_db()
        self.assertEqual(borrow.status, "return_requested")
        self.assertEqual(self.book.available_copies, 0)  # hali qabul qilinmagan

        self.client.force_login(self.lib)
        self.client.post(reverse("library:librarian_return", args=[borrow.pk]))
        borrow.refresh_from_db()
        self.assertEqual(borrow.status, "returned")
        self.assertEqual(borrow.received_by, self.lib)
        self.assertEqual(self.book.available_copies, 1)

    def test_reject_and_cancel(self):
        self.client.force_login(self.ali)
        self.client.post(reverse("library:borrow", args=[self.book.pk]))
        borrow = Borrow.objects.get(user=self.ali)
        self.client.force_login(self.lib)
        self.client.post(reverse("library:librarian_reject", args=[borrow.pk]), {"note": "Kitob ta'mirda"})
        borrow.refresh_from_db()
        self.assertEqual((borrow.status, borrow.note), ("rejected", "Kitob ta'mirda"))
        self.assertEqual(self.book.available_copies, 1)

        self.client.force_login(self.ali)
        self.client.post(reverse("library:borrow", args=[self.book.pk]))
        self.client.post(reverse("library:cancel", args=[self.book.pk]))
        self.assertEqual(Borrow.objects.filter(user=self.ali, status="cancelled").count(), 1)

    def test_librarian_dashboard_access(self):
        pending = User.objects.create_user("plib", "plib@example.com", "x")
        Profile.objects.create(user=pending, role="librarian", is_approved=False)
        for user, expected in ((self.ali, 302), (pending, 302), (self.lib, 200)):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("library:librarian")).status_code, expected)

    def test_admin_approves_librarian(self):
        admin = User.objects.create_superuser("boss", "boss@example.com", "x")
        pending = User.objects.create_user("plib", "plib@example.com", "x")
        profile = Profile.objects.create(user=pending, role="librarian", is_approved=False)
        self.client.force_login(admin)
        self.client.post(
            "/admin/accounts/profile/",
            {"action": "approve_librarians", "_selected_action": [profile.pk]},
        )
        profile.refresh_from_db()
        self.assertTrue(profile.is_approved)
        self.assertIsNotNone(profile.approved_at)


class InventoryCopyTests(TestCase):
    """Kitob berishda aniq nusxa (inventar raqami) tanlanadi."""

    def setUp(self):
        author = Author.objects.create(name="Cho'lpon")
        self.book = Book.objects.create(title="Kecha va kunduz", author=author, total_copies=2)
        self.c1 = BookCopy.objects.create(book=self.book, inventory_number="5001", row_number=1)
        self.c2 = BookCopy.objects.create(book=self.book, inventory_number="5002", row_number=2)
        self.lib = User.objects.create_user("lib", "lib@example.com", "x", first_name="Kutubxonachi")
        Profile.objects.create(user=self.lib, role="librarian", is_approved=True)
        self.ali = User.objects.create_user("ali", "ali@example.com", "x", first_name="Ali")
        self.vali = User.objects.create_user("vali", "vali@example.com", "x", first_name="Vali")
        for u in (self.ali, self.vali):
            Profile.objects.create(user=u, role="teacher")

    def _request(self, user):
        self.client.force_login(user)
        self.client.post(reverse("library:borrow", args=[self.book.pk]))
        return Borrow.objects.get(user=user, book=self.book, status="requested")

    def _issue(self, borrow, copy):
        self.client.force_login(self.lib)
        data = {"copy": copy.pk if copy else "", "borrowed_at": "2026-12-12T10:30", "due_date": "2026-12-20"}
        r = self.client.post(reverse("library:librarian_approve", args=[borrow.pk]), data)
        borrow.refresh_from_db()
        return r

    def test_librarian_picks_copy_and_it_is_shown(self):
        b = self._request(self.ali)
        self.client.force_login(self.lib)
        page = self.client.get(reverse("library:librarian_approve", args=[b.pk])).content.decode()
        self.assertIn("Inv. 5001", page)
        self.assertIn("Inv. 5002", page)

        self._issue(b, self.c2)
        self.assertEqual((b.status, b.copy), ("active", self.c2))

        # Kitob sahifasida: kimda qaysi nusxa, va nusxalar ro'yxatida holati
        detail = self.client.get(reverse("library:book_detail", args=[self.book.pk])).content.decode()
        self.assertIn('<span class="inv-tag">5002</span>', detail)
        self.assertIn("Alida", detail)
        self.assertIn("1 tasi berilgan", detail)
        # Panelda inventar raqami bo'yicha qidirish
        panel = self.client.get(reverse("library:librarian"), {"tab": "active", "q": "5002"}).content.decode()
        self.assertIn("inv. 5002", panel)

    def test_held_copy_is_not_offered_and_cannot_be_reused(self):
        b1, b2 = self._request(self.ali), self._request(self.vali)
        self._issue(b1, self.c1)
        self.client.force_login(self.lib)
        page = self.client.get(reverse("library:librarian_approve", args=[b2.pk])).content.decode()
        self.assertNotIn("Inv. 5001", page)
        self.assertIn("Inv. 5002", page)

        # Qo'lda band nusxani yuborishga urinish — forma qabul qilmaydi
        self._issue(b2, self.c1)
        self.assertEqual(b2.status, "requested")
        # Nusxa tanlanmasa ham berilmaydi (kitobda inventar raqamlari bor)
        self._issue(b2, None)
        self.assertEqual(b2.status, "requested")

        # Ali qaytargach, 5001 yana javonda
        self.client.force_login(self.lib)
        self.client.post(reverse("library:librarian_return", args=[b1.pk]))
        self._issue(b2, self.c1)
        self.assertEqual((b2.status, b2.copy), ("active", self.c1))

    def test_book_without_inventory_can_still_be_issued(self):
        self.book.copies.all().delete()
        b = self._request(self.ali)
        self._issue(b, None)
        self.assertEqual(b.status, "active")
        self.assertIsNone(b.copy)


class ReminderTests(TestCase):
    """Muddat yaqinlashganda va o'tganda email eslatmalari."""

    def setUp(self):
        from datetime import timedelta

        self.td = timedelta
        author = Author.objects.create(name="Erkin Vohidov")
        self.lib = User.objects.create_user("lib", "lib@example.com", "x")
        Profile.objects.create(user=self.lib, role="librarian", is_approved=True)
        self.now = timezone.now()

        def make(username, email, due_in_days, status="active"):
            u = User.objects.create_user(username, email, "x", first_name=username.title())
            book = Book.objects.create(title=f"Kitob {username}", author=author, total_copies=1)
            copy = BookCopy.objects.create(book=book, inventory_number=f"7{len(username)}00")
            b = Borrow.objects.create(user=u, book=book)
            b.approve(self.lib, self.now - self.td(days=10), self.now + self.td(days=due_in_days), copy)
            if status != "active":
                Borrow.objects.filter(pk=b.pk).update(status=status)
            return b

        self.soon = make("aziz", "aziz@example.com", 1)            # 1 kun qoldi → eslatma
        self.later = make("botir", "botir@example.com", 10)        # hali erta → xat yo'q
        self.late = make("dilshod", "dilshod@example.com", -3)     # 3 kun o'tgan → ogohlantirish
        self.returning = make("eldor", "eldor@example.com", 1, "return_requested")  # topshirmoqda → xat yo'q
        self.no_mail = make("farrux", "", 1)                       # emaili yo'q

    def test_command_sends_each_notice_once(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("send_reminders", stdout=out)
        self.assertIn("yaqinlashgani haqida: 1 ta", out.getvalue())
        self.assertIn("o'tgani haqida: 1 ta", out.getvalue())
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["aziz@example.com", "dilshod@example.com"])

        soon_mail = next(m for m in mail.outbox if m.to == ["aziz@example.com"])
        self.assertIn("yaqinlashdi", soon_mail.subject)
        self.assertIn("ertaga", soon_mail.body)
        self.assertIn("Inventar raqami: 7400", soon_mail.body)
        self.assertIn("/my-books/", soon_mail.body)
        late_mail = next(m for m in mail.outbox if m.to == ["dilshod@example.com"])
        self.assertIn("o'tdi", late_mail.subject)
        self.assertIn("3 kun oldin", late_mail.body)

        # Qayta ishga tushirilsa — hech narsa qayta ketmaydi
        call_command("send_reminders", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 2)

        # "Yaqinlashdi" xati olgan kitob muddati o'tsa — endi "o'tdi" xati keladi
        Borrow.objects.filter(pk=self.soon.pk).update(due_date=self.now - self.td(hours=1))
        call_command("send_reminders", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 3)
        self.assertIn("o'tdi", mail.outbox[-1].subject)

    def test_dry_run_sends_nothing(self):
        from io import StringIO

        from django.core.management import call_command

        out = StringIO()
        call_command("send_reminders", "--dry-run", stdout=out)
        self.assertIn("[sinov]", out.getvalue())
        self.assertEqual(len(mail.outbox), 0)
        self.soon.refresh_from_db()
        self.assertIsNone(self.soon.reminder_sent_at)

    def test_librarian_button(self):
        self.client.force_login(self.lib)
        page = self.client.get(reverse("library:librarian")).content.decode()
        self.assertIn("Hozir yuborilmagan: <b>2 ta</b>", page)
        r = self.client.post(reverse("library:librarian_reminders"), follow=True)
        self.assertContains(r, "muddati yaqinlashgan — 1 ta, muddati o&#x27;tgan — 1 ta")
        self.assertEqual(len(mail.outbox), 2)

        # Oddiy foydalanuvchi tugmani bosa olmaydi
        self.client.force_login(self.soon.user)
        self.client.post(reverse("library:librarian_reminders"))
        self.assertEqual(len(mail.outbox), 2)


class CeleryReminderTests(TestCase):
    """Celery vazifalari: muddatdan 1 kun oldin eslatma."""

    def setUp(self):
        from datetime import timedelta

        self.td = timedelta
        self.now = timezone.now()
        author = Author.objects.create(name="Said Ahmad")
        self.lib = User.objects.create_user("lib", "lib@example.com", "x")
        Profile.objects.create(user=self.lib, role="librarian", is_approved=True)
        self.ali = User.objects.create_user("ali", "ali@example.com", "x", first_name="Ali")
        Profile.objects.create(user=self.ali, role="student", group="101")
        self.book = Book.objects.create(title="Ufq", author=author, total_copies=1)

    def _give(self, due_in):
        b = Borrow.objects.create(user=self.ali, book=self.book)
        b.approve(self.lib, self.now - self.td(days=5), self.now + due_in)
        return b

    def test_one_day_before_window(self):
        from library import tasks

        far = self._give(self.td(days=1, hours=6))   # 1 kundan ko'p qoldi → hali xat yo'q
        r = tasks.send_due_reminders_task.delay().get()
        self.assertEqual(r, {"due_soon": 0, "overdue": 0})
        self.assertEqual(len(mail.outbox), 0)

        Borrow.objects.filter(pk=far.pk).update(due_date=self.now + self.td(hours=20))  # 1 kundan kam
        r = tasks.send_due_reminders_task.delay().get()
        self.assertEqual(r["due_soon"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("ertaga", mail.outbox[0].body)

        # Qayta ishga tushsa ham ikkinchi xat ketmaydi
        tasks.send_due_reminders_task.delay().get()
        self.assertEqual(len(mail.outbox), 1)

    def test_single_task_rechecks_state(self):
        from library import tasks

        b = self._give(self.td(hours=10))
        Borrow.objects.filter(pk=b.pk).update(status="returned")   # kitob allaqachon qaytarildi
        self.assertFalse(tasks.send_reminder_email.delay(b.pk).get()["sent"])
        self.assertEqual(len(mail.outbox), 0)

    def test_issue_schedules_eta_one_day_before_due(self):
        from unittest import mock

        from django.test import override_settings

        from library import tasks

        self.client.force_login(self.ali)
        self.client.post(reverse("library:borrow", args=[self.book.pk]))
        borrow = Borrow.objects.get(user=self.ali, status="requested")
        self.client.force_login(self.lib)
        with override_settings(CELERY_TASK_ALWAYS_EAGER=False), \
                mock.patch.object(tasks.send_reminder_email, "apply_async") as apply_async, \
                self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse("library:librarian_approve", args=[borrow.pk]),
                {"borrowed_at": "2026-12-12T10:30", "due_date": "2026-12-25"},
            )
        borrow.refresh_from_db()
        apply_async.assert_called_once()
        args, kwargs = apply_async.call_args
        self.assertEqual(args[0], (borrow.pk, "due_soon"))
        self.assertEqual(kwargs["eta"], borrow.due_date - self.td(days=1))

    def test_issue_works_when_redis_is_down(self):
        from unittest import mock

        from django.test import override_settings

        from library import tasks

        b = self._give(self.td(days=5))
        with override_settings(CELERY_TASK_ALWAYS_EAGER=False), \
                mock.patch.object(tasks.send_reminder_email, "apply_async", side_effect=ConnectionError("redis")):
            self.assertIsNone(tasks.schedule_due_reminder(b))  # xato chiqarmaydi


class EnvFileTests(TestCase):
    def test_parse_env(self):
        from config.env import parse_env

        text = (
            "# izoh\n"
            "EMAIL_HOST_USER = kutubxona@gmail.com\n"
            "EMAIL_HOST_PASSWORD=\"abcd efgh ijkl mnop\"\n"
            "BO'SH QATOR YO'Q\n"
            "\n"
            "SITE_URL=http://127.0.0.1:8000\n"
        )
        self.assertEqual(
            parse_env(text),
            {
                "EMAIL_HOST_USER": "kutubxona@gmail.com",
                "EMAIL_HOST_PASSWORD": "abcd efgh ijkl mnop",
                "SITE_URL": "http://127.0.0.1:8000",
            },
        )

    def test_tests_never_use_real_smtp(self):
        from django.conf import settings

        self.assertTrue(settings.TESTING)
        self.assertNotIn("smtp", settings.EMAIL_BACKEND)


class ImportFundTests(TestCase):
    def test_import_groups_copies_and_skips_price(self):
        import tempfile
        from pathlib import Path

        import openpyxl
        from django.core.management import call_command

        wb = openpyxl.Workbook()
        wb.create_sheet("Лист2")
        ws = wb["Лист2"]
        ws.append([None, "Дарсликларни ҳисобга олиш инвентар дафтари"])
        ws.append([])
        ws.append(["№", "Inven-tar raqami", "Дарслик номи", "Муаллифи", "Нашр йили", "нархи", "тили"])
        ws.append([1, 2008, "Жаҳон тарихи ", "М.Лафасов", "2008 йил", 3275, "ўзбек "])
        ws.append([2, 2009, "Жаҳон тарихи ", "М.Лафасов", "2008 йил", 3275, "ўзбек "])
        ws.append([None, None, None, None, None, None, None])
        ws.append([None, "SOVG'A TARIQASIDA BERILGAN ADABIYOTLAR"])
        ws.append([3, 1, "Chinor", None, '"Yangi asr avlodi" Toshkent 2018', None, "rus"])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fond.xlsx"
            wb.save(path)
            call_command("import_fund", str(path), stdout=open(Path(d) / "out.txt", "w", encoding="utf-8"))

        self.assertEqual(Book.objects.count(), 2)
        self.assertEqual(BookCopy.objects.count(), 3)
        book = Book.objects.get(title="Жаҳон тарихи")
        self.assertEqual(book.total_copies, 2)
        self.assertEqual((book.year, book.language, book.publication), (2008, "O'zbek", "2008 йил"))
        self.assertEqual(
            sorted(book.copies.values_list("inventory_number", flat=True)), ["2008", "2009"]
        )
        chinor = Book.objects.get(title="Chinor")
        self.assertEqual(chinor.copies.get().section.name, "SOVG'A TARIQASIDA BERILGAN ADABIYOTLAR")
        self.assertEqual(chinor.language, "Rus")
        self.assertFalse(any("price" in f.name or "narx" in f.name for f in Book._meta.get_fields()))

        # Kirill harflarida katta-kichik harfsiz qidiruv va inventar bo'yicha qidiruv
        r = self.client.get(reverse("library:book_list"), {"q": "жаҳон"})
        self.assertContains(r, "Жаҳон тарихи")
        r = self.client.get(reverse("library:book_list"), {"q": "2009"})
        self.assertContains(r, "Жаҳон тарихи")
        r = self.client.get(reverse("library:book_list"), {"letter": "Ж"})
        self.assertContains(r, "Жаҳон тарихи")
        self.assertNotContains(r, "Chinor")


class RegistrationTests(TestCase):
    def test_register_with_email_code(self):
        r = self.client.post(
            reverse("accounts:register"),
            {
                "username": "nodir",
                "first_name": "Nodir",
                "email": "nodir@example.com",
                "phone": "90 123 45 67",
                "role": "student",
                "group": "210-guruh",
                "password1": "Kitob-2026-xyz",
                "password2": "Kitob-2026-xyz",
            },
        )
        self.assertRedirects(r, reverse("accounts:verify"))
        user = User.objects.get(username="nodir")
        self.assertFalse(user.is_active)
        self.assertEqual(len(mail.outbox), 1)
        code = re.search(r"\b(\d{6})\b", mail.outbox[0].body).group(1)

        r = self.client.post(reverse("accounts:verify"), {"code": "000000" if code != "000000" else "111111"})
        self.assertContains(r, "Kod noto")

        r = self.client.post(reverse("accounts:verify"), {"code": code})
        self.assertRedirects(r, reverse("library:book_list"))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(user.profile.phone, "+998901234567")
        self.assertEqual(user.profile.role_label, "O'quvchi, 210-guruh")

        r = self.client.get(reverse("accounts:profile"))
        self.assertContains(r, "210-guruh")
        self.assertContains(r, "+998901234567")

    def _post_register(self, **overrides):
        data = {
            "username": "test1",
            "first_name": "Test",
            "email": "test1@example.com",
            "phone": "+998 91 111 22 33",
            "role": "student",
            "group": "",
            "password1": "Kitob-2026-xyz",
            "password2": "Kitob-2026-xyz",
        }
        data.update(overrides)
        return self.client.post(reverse("accounts:register"), data)

    def test_student_requires_group_teacher_does_not(self):
        r = self._post_register()
        self.assertContains(r, "qaysi guruhda")
        self.assertFalse(User.objects.filter(username="test1").exists())

        r = self._post_register(role="teacher", group="eski guruh")
        self.assertRedirects(r, reverse("accounts:verify"))
        profile = User.objects.get(username="test1").profile
        self.assertEqual(profile.role, "teacher")
        self.assertEqual(profile.group, "")

    def test_librarian_registration_waits_for_admin(self):
        r = self._post_register(role="librarian", group="x")
        self.assertRedirects(r, reverse("accounts:verify"))
        profile = User.objects.get(username="test1").profile
        self.assertEqual(profile.role, "librarian")
        self.assertFalse(profile.is_approved)
        self.assertEqual(profile.group, "")
        self.assertFalse(profile.is_librarian)

    def test_invalid_and_duplicate_phone(self):
        r = self._post_register(phone="12345", group="1-guruh")
        self.assertContains(r, "+998 XX XXX XX XX")

        owner = User.objects.create_user("bor", "bor@example.com", "x")
        Profile.objects.create(user=owner, phone="+998911112233")
        r = self._post_register(group="1-guruh")
        self.assertContains(r, "telefon raqam bilan allaqachon")

    def test_profile_edit(self):
        user = User.objects.create_user("lola", "lola@example.com", "x", first_name="Lola")
        Profile.objects.create(user=user, role="student", group="1-guruh", phone="+998901112233")
        self.client.force_login(user)
        r = self.client.post(
            reverse("accounts:profile_edit"),
            {"first_name": "Lola", "last_name": "Karimova", "phone": "+998901112233", "role": "teacher", "group": ""},
        )
        self.assertRedirects(r, reverse("accounts:profile"))
        user.refresh_from_db()
        self.assertEqual(user.profile.role, "teacher")
        self.assertEqual(user.last_name, "Karimova")

    def test_login_with_email(self):
        User.objects.create_user("lola", "lola@example.com", "Parol12345!")
        ok = self.client.login(username="lola@example.com", password="Parol12345!")
        self.assertTrue(ok)
