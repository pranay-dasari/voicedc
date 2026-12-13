FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir \
      "fastapi>=0.115" \
      "uvicorn[standard]>=0.30" \
      "sqlalchemy[asyncio]>=2.0" \
      "alembic>=1.13" \
      "asyncpg>=0.29" \
      "pydantic>=2.7" \
      "pydantic-settings>=2.3" \
      "pyjwt>=2.9" \
      "google-genai>=1.0"

COPY backend/ .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
