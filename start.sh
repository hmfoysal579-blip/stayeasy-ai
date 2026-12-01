#!/bin/sh
set -e

echo '=== StayEasy.ai backend starting ==='
echo APP_ENV=${APP_ENV:-development}

echo 'Running alembic upgrade head...'
alembic upgrade head
echo 'Migrations complete.'

echo 'Starting uvicorn...'
exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips="*"
