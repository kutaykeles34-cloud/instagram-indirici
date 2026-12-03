FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PORT=10000
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -U -r requirements.txt

COPY . .

# Uzun videolar için zaman aşımı yüksek tutuldu
CMD gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 16 --timeout 600
