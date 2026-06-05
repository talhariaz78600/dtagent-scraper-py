#!/bin/sh
set -e

export DJANGO_SETTINGS_MODULE=config.settings

python manage.py run_scheduler &
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 2 \
    --timeout 120
