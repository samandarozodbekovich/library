"""ZarKitob loyihasi sozlamalari."""
import os
import sys
from pathlib import Path

from .env import load_env

BASE_DIR = Path(__file__).resolve().parent.parent

# Maxfiy sozlamalar (Gmail paroli va h.k.) .env faylida turadi — u gitga qo'shilmaydi.
# Testlar paytida .env o'qilmaydi, shunda testlar hech qachon haqiqiy xat yubormaydi.
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
if not TESTING:
    load_env(BASE_DIR / ".env")


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _env_list(name):
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


# Render.com kabi serverlarda RENDER=true muhit o'zgaruvchisi avtomatik beriladi.
ON_RENDER = _env_bool("RENDER")

# Serverda SECRET_KEY va DEBUG muhit o'zgaruvchilaridan olinadi (render.yaml ga qarang).
DEBUG = _env_bool("DEBUG", default=not ON_RENDER)
SECRET_KEY = os.environ.get("SECRET_KEY") or (
    "django-insecure-kutubxona-xaritasi-dev-key-almashtiring" if DEBUG or TESTING else ""
)
if not SECRET_KEY:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured("Serverda SECRET_KEY muhit o'zgaruvchisini bering.")

ALLOWED_HOSTS = ["localhost", "127.0.0.1"] + _env_list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = _env_list("CSRF_TRUSTED_ORIGINS")
# Render saytga beradigan manzil (masalan zarkitob.onrender.com) avtomatik qo'shiladi
RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_EXTERNAL_HOSTNAME}")

# Admin panel manzili. Serverda taxmin qilib bo'lmaydigan manzil bering, masalan ADMIN_URL=boshqaruv-7k2p/
ADMIN_URL = os.environ.get("ADMIN_URL", "admin/").strip("/") + "/"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "library",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.roles",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        # Serverda doimiy disk ulangan bo'lsa SQLITE_PATH=/var/data/db.sqlite3 kabi beriladi
        "NAME": os.environ.get("SQLITE_PATH") or BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Username yoki email bilan kirish
AUTHENTICATION_BACKENDS = [
    "accounts.backends.EmailOrUsernameBackend",
]

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
# collectstatic shu papkaga yig'adi, serverda fayllarni WhiteNoise beradi
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG or TESTING
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# HTTPS orqali ishlaganda xavfsizlik sozlamalari (Render HTTPS ni o'zi beradi)
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = _env_bool("SECURE_SSL_REDIRECT", default=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "3600"))
    SECURE_CONTENT_TYPE_NOSNIFF = True

# Xatolar Render loglarida ko'rinishi uchun konsolga yoziladi
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "library:book_list"
LOGOUT_REDIRECT_URL = "library:book_list"

# Email. Gmail orqali yuborish uchun .env fayliga EMAIL_HOST_USER (Gmail manzil) va
# EMAIL_HOST_PASSWORD (Google "ilova paroli", 16 belgi) yoziladi — .env.example ga qarang.
# Ular berilmasa, xatlar console (terminal) ga chiqariladi.
_mail_user = os.environ.get("EMAIL_HOST_USER", "").strip()
_mail_password = os.environ.get("EMAIL_HOST_PASSWORD", "").replace(" ", "")  # Google parolni bo'shliq bilan ko'rsatadi
if _mail_user and _mail_password:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.gmail.com")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = _mail_user
    EMAIL_HOST_PASSWORD = _mail_password
    EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1"
    EMAIL_TIMEOUT = 20
    # Gmail boshqa manzildan yuborishga ruxsat bermaydi, shuning uchun jo'natuvchi — shu Gmail
    DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", f"ZarKitob <{_mail_user}>")
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "ZarKitob <noreply@zarkitob.local>")
EMAIL_IS_LIVE = EMAIL_BACKEND.endswith("smtp.EmailBackend")

# Eslatmalardagi havolalar uchun sayt manzili
SITE_URL = os.environ.get("SITE_URL", "http://127.0.0.1:8000")

# Tasdiqlash kodi necha daqiqa amal qiladi
VERIFICATION_CODE_TTL_MINUTES = 10
# Kitob necha kunga beriladi
BORROW_DAYS = 14
# Muddat tugashidan necha kun oldin eslatma yuboriladi
REMINDER_DAYS_BEFORE = 1

# ---- Celery (fon vazifalari) — broker va natijalar Redis'da ----
CELERY_BROKER_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
# Serverda REDIS_URL berilmasa Celery ishlatilmaydi: kitob berishda Redis kutilmaydi,
# eslatmalarni kutubxonachi panelidagi tugma yuboradi.
CELERY_ENABLED = bool(os.environ.get("REDIS_URL")) or not ON_RENDER
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_RESULT_EXPIRES = 60 * 60 * 24
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# Redis o'chiq bo'lsa, sayt osilib qolmasin: tez xato berib, zaxira yo'lga o'tamiz
CELERY_BROKER_TRANSPORT_OPTIONS = {
    "max_retries": 1, "interval_start": 0, "interval_step": 0.5, "interval_max": 1,
    "socket_connect_timeout": 2,
    # Uzoq muddatga (ETA) rejalashtirilgan vazifalar har soatda qayta yuborilmasin
    "visibility_timeout": 60 * 60 * 24 * 7,
}
# Testlarda Redis kerak emas — vazifalar shu jarayonning o'zida bajariladi
CELERY_TASK_ALWAYS_EAGER = TESTING
CELERY_TASK_EAGER_PROPAGATES = TESTING
# Celery beat jadvali: har soatda muddati 1 kun qolgan / o'tgan kitoblarni tekshiradi.
# Har xat bir marta ketadi (Borrow.reminder_sent_at), shuning uchun tez-tez tekshirish xavfsiz.
CELERY_BEAT_SCHEDULE = {
    "muddat-eslatmalari-har-soatda": {
        "task": "library.tasks.send_due_reminders_task",
        "schedule": 60 * 60,
    },
}
