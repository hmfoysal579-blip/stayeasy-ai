# StayEasy.ai backend - production container
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PORT=8000

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl libpq5 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY backend ./backend
COPY migrations ./migrations
COPY alembic.ini .
COPY start.sh .
RUN chmod +x start.sh

RUN mkdir -p /app/data/database /app/data/documents

EXPOSE 8000
CMD ["./start.sh"]
