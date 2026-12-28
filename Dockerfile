FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GLEAN_HOST=0.0.0.0 \
    GLEAN_DATABASE_PATH=/data/glean.sqlite3

RUN groupadd --gid 10001 glean \
    && useradd --uid 10001 --gid glean --create-home glean \
    && mkdir -p /data \
    && chown -R glean:glean /data

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --no-cache-dir ".[server]" \
    && python -m pip cache purge

USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2)" || exit 1

CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${GLEAN_PORT:-8080} --workers 2 --timeout 30 glean_grocery_list_exchange_and_availability_network.wsgi:application"]
