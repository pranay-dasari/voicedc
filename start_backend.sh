#!/bin/sh
# Load .env if present (allows GEMINI_MODE=live and GEMINI_API_KEY to be set there)
if [ -f backend/.env ]; then
  set -a
  . backend/.env
  set +a
fi

# Defaults (overridden by .env if set there)
: "${DATABASE_URL:=postgresql+asyncpg://voicedc@127.0.0.1:5432/voicedc}"
: "${GEMINI_MODE:=mock}"
: "${APP_SECRET:=dev_secret_not_for_production}"
: "${ALLOWED_ORIGINS:=http://localhost:5173,http://127.0.0.1:5173}"
: "${DEMO_PINS:=clerk:1111,accounts:2222,supervisor:3333}"

export DATABASE_URL GEMINI_MODE APP_SECRET ALLOWED_ORIGINS DEMO_PINS

exec backend/.venv/bin/uvicorn app.main:app --app-dir backend --port 8000 --reload
