"""Loyiha papkasidagi .env faylidan sozlamalarni o'qish (qo'shimcha kutubxonasiz).

.env formati:  KALIT=qiymat   (# bilan boshlangan qatorlar — izoh)
Muhitda (environment) allaqachon berilgan qiymatlar ustun turadi.
"""
import os
from pathlib import Path


def parse_env(text):
    values = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def load_env(path):
    path = Path(path)
    if not path.is_file():
        return
    for key, value in parse_env(path.read_text(encoding="utf-8-sig")).items():
        os.environ.setdefault(key, value)
