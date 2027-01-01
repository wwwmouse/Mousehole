FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements.lock

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

RUN adduser --disabled-password --gecos "" --uid 1000 appuser \
    && mkdir -p /data/storage /data/data \
    && chown -R appuser:appuser /app /data

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"

# Fix bind-mounted volume ownership from legacy root-mode runs, then immediately
# drop privileges to non-root appuser (uid/gid 1000) before migrations and uvicorn.
CMD ["sh", "-c", "mkdir -p /data/storage /data/data && chown -R appuser:appuser /data/storage /data/data && exec setpriv --reuid=1000 --regid=1000 --init-groups sh -c 'python -m alembic upgrade head && exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000'"]
