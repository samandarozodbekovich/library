#!/usr/bin/env bash
# Render "Build Command": bash build.sh
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt
python manage.py collectstatic --no-input
