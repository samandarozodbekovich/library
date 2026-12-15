# ZarKitob

*Kitobni toping — kimda ekanini biling.*

Python + Django da yozilgan kutubxona loyihasi.

## Imkoniyatlar

- **Ro'yxatdan o'tish email kod orqali** — 6 xonali kod yuboriladi (hozircha server terminaliga chiqadi), 10 daqiqa amal qiladi, 5 ta urinish.
- **Kirish** — username yoki email bilan.
- **Kitoblar ro'yxati** — qidiruv (kitob yoki adib nomi), adib bo'yicha filtr, alifbo harfi bo'yicha filtr, saralash (A→Z, Z→A, adib bo'yicha, mavjudlari avval, yangilari), "faqat mavjud" belgisi.
- **Kitobni olish / qaytarish** — har bir kitobning nechta nusxasi borligi hisobga olinadi.
- **Kitob qolmasa** — kitob sahifasida uni hozir qaysi foydalanuvchilar olgani, qachon olgani va qaytarish muddati ko'rsatiladi.
- **Mening kitoblarim** — hozir sizdagi kitoblar va tarix.
- **Admin panel** — kitob, adib, ijaralarni boshqarish.

## Ishga tushirish (Windows PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_books
python manage.py createsuperuser
python manage.py runserver
```

Brauzerda: http://127.0.0.1:8000/

Ro'yxatdan o'tganingizda tasdiqlash kodi `runserver` ishlayotgan terminalda chiqadi.

## Haqiqiy emailga o'tkazish

`config/settings.py` da `EMAIL_BACKEND` ni SMTP ga almashtiring:

```python
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = "..."
EMAIL_HOST_PASSWORD = "..."  # parolni muhit o'zgaruvchisidan o'qing
```

## Render.com ga chiqarish

Loyiha `db.sqlite3` bazasi bilan birga gitga push qilinadi (`.gitignore` dan olib tashlangan).
**Repozitoriyni private qiling**: bazada foydalanuvchilar ma'lumotlari va parol xeshlari bor.

1. Kodni GitHub'ga push qiling (`git add . && git commit && git push`).
2. Render Dashboard → **New → Blueprint** → repozitoriyni tanlang. `render.yaml` hammasini o'zi sozlaydi:
   build `bash build.sh`, start `bash scripts/render_start.sh`, 1 GB doimiy disk `/var/data`.
3. So'ralgan qiymatlarni kiriting:
   - `ADMIN_URL` — admin panel manzili, masalan `boshqaruv-7k2p/` (sayt: `https://...onrender.com/boshqaruv-7k2p/`)
   - `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` — Gmail va ilova paroli
   - `SITE_URL` — `https://zarkitob.onrender.com` kabi
4. Birinchi ishga tushishda repodagi `db.sqlite3` diskka nusxalanadi va keyin diskdagi baza ishlatiladi.
   Shuning uchun keyingi push'lar saytdagi ma'lumotlarni **o'chirmaydi**. Bazani qaytadan
   yuklamoqchi bo'lsangiz, Render Shell'da `rm /var/data/db.sqlite3` qilib, servisni restart qiling.

**Free rejada:** disk ulab bo'lmaydi (har deploy/restartda baza push qilingan holatiga qaytadi)
va Render SMTP portlarini yopgan, ya'ni Gmail orqali tasdiqlash kodi ketmaydi. Shuning uchun `render.yaml`
da `plan: starter` turibdi.

**Eslatmalar (Celery):** Render'da `REDIS_URL` berilmasa Celery o'chiq bo'ladi; eslatmalarni
kutubxonachi panelidagi "Eslatmalarni yuborish" tugmasi yuboradi.

**Panellar:** admin panel (`ADMIN_URL`) — kitob, adib, foydalanuvchi va kutubxonachilarni tasdiqlash.
Kutubxonachi paneli (`/librarian/`) — alohida sahifa, so'rovlarni tasdiqlash va kitob berish/qaytarish.
Kutubxonachi admin panelga kira olmaydi; admin (`is_staff`) esa ikkala panelga ham kira oladi.
