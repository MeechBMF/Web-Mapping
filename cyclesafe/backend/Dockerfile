# Image for the Django API.
# python:slim keeps the image small; we add only the C libraries GeoDjango
# needs (GDAL pulls in GEOS and PROJ) and remove the apt cache afterwards.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends gdal-bin \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies first: Docker caches this layer, so rebuilding after
# a code change doesn't reinstall every package.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Don't run the web server as root.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
CMD ["sh", "entrypoint.sh"]
