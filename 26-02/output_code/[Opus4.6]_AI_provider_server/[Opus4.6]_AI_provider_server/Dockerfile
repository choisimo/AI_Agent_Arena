FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN groupadd --system appgroup && useradd --system --gid appgroup --create-home appuser

WORKDIR /app

COPY pyproject.toml .

RUN pip install --no-cache-dir -e . && \
    pip install --no-cache-dir gunicorn

COPY app/ app/

RUN mkdir -p /home/appuser/.config/ai-provider-server \
    && mkdir -p /app/data \
    && chown -R appuser:appgroup /home/appuser \
    && chown -R appuser:appgroup /app

VOLUME ["/app/data", "/var/log/ai-provider-server"]

USER appuser

ENV HOME=/home/appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
