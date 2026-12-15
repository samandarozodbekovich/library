@echo off
rem ZarKitob: Redis, Celery worker va Celery beat'ni alohida oynalarda ishga tushiradi.
rem Oynalarni yopsangiz, ular to'xtaydi. Sayt (runserver) alohida ishga tushiriladi.

cd /d "%~dp0.."
if not exist logs mkdir logs

rem 1) Redis (faqat shu kompyuterdan ulanish mumkin: 127.0.0.1:6379)
start "ZarKitob Redis" /min "tools\redis\redis-server.exe" "tools\redis\redis.windows.conf" --bind 127.0.0.1 --dir "%cd%\tools\redis"
timeout /t 2 /nobreak >nul

rem 2) Celery worker — vazifalarni bajaradi (Windows'da --pool=solo shart)
start "ZarKitob Celery worker" "venv\Scripts\celery.exe" -A config worker --pool=solo -l info

rem 3) Celery beat — har soatda muddat eslatmalarini tekshiradi
start "ZarKitob Celery beat" "venv\Scripts\celery.exe" -A config beat -l info --schedule "logs\celerybeat-schedule"

echo Redis, Celery worker va Celery beat ishga tushirildi (3 ta yangi oyna).
