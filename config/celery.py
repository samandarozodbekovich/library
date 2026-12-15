"""ZarKitob uchun Celery ilovasi (broker — Redis).

Ishga tushirish (Windows'da `--pool=solo` kerak):
    venv\\Scripts\\celery.exe -A config worker --pool=solo -l info
    venv\\Scripts\\celery.exe -A config beat -l info
"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("zarkitob")
# Django settings'dagi CELERY_ bilan boshlangan sozlamalar o'qiladi
app.config_from_object("django.conf:settings", namespace="CELERY")
# Har bir ilovadagi tasks.py avtomatik topiladi
app.autodiscover_tasks()
