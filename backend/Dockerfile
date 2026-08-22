# Backend image. Deliberately plain: one stage, no build step, because the app is pure
# Python with no compiled assets. psycopg[binary] ships wheels, so no libpq build-deps.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Requirements first so a code change does not invalidate the dependency layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Non-root. The local-storage fallback writes to ./uploads, so that must be owned by it.
RUN useradd --create-home --uid 10001 askmycity \
    && mkdir -p /app/uploads \
    && chown -R askmycity:askmycity /app
USER askmycity

EXPOSE 8000

# Migrations run before the server starts, so a deploy can never serve against an older
# schema. `upgrade head` is idempotent, which is what makes it safe on every boot.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
