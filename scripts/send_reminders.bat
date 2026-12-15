@echo off
rem ZarKitob: qaytarish muddati haqida email eslatmalarini yuboradi.
rem Asosiy yo'l endi Celery (scripts\celery_start.bat). Bu fayl — Celery'siz qo'lda yuborish uchun.
rem Natija logs\eslatmalar.log fayliga yoziladi.

chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0.."
if not exist logs mkdir logs

echo ==== %date% %time% ==== >> logs\eslatmalar.log
"venv\Scripts\python.exe" manage.py send_reminders >> logs\eslatmalar.log 2>&1
