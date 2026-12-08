set -e

echo "Applying database migrations..."
python manage.py migrate --noinput

echo "Collecting static files for the admin..."
python manage.py collectstatic --noinput

if [ -n "$DJANGO_SUPERUSER_USERNAME" ]; then
    python manage.py createsuperuser --noinput 2>/dev/null || echo "Superuser already exists."
fi

if [ "$IMPORT_OSM_ON_START" = "1" ]; then
    python manage.py import_osm --if-empty || echo "OSM import failed - run it manually later."
fi

echo "Starting Gunicorn..."
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --timeout 120 \
    --access-logfile -
