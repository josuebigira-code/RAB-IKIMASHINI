#!/bin/bash
python manage.py migrate --noinput
python manage.py collectstatic --noinput
gunicorn rab_machinery_system.wsgi:application --bind 0.0.0.0:$PORT
