FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# django-oidc-common is installed from GitHub, so pip needs git for this step
# only; it's removed again in the same layer.
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && pip install --no-cache-dir -r requirements.txt \
    && apt-get purge -y --auto-remove git && rm -rf /var/lib/apt/lists/*

COPY . .

# Never run as root. The container's root filesystem is read-only too; the
# database is on the /data volume, which starts out owned by this user.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && mkdir /data && chown 10001:10001 /data
USER 10001

EXPOSE 8000
ENTRYPOINT ["/app/entrypoint.sh"]
