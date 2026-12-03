FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home --uid 1000 bot \
    && mkdir -p /app/data /app/media \
    && chown -R bot:bot /app

USER bot

VOLUME ["/app/data", "/app/media"]

# Polling by default.  For webhooks also expose WEBHOOK_PORT (default 8080).
CMD ["python", "bot.py"]
