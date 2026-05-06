FROM python:3.12-slim

WORKDIR /app

COPY backend/ ./backend/
COPY requirements.txt .

RUN pip install --no-cache-dir fastapi uvicorn pydantic pydantic-settings httpx rapidfuzz python-dotenv

EXPOSE 8000

ENV NEON_DATABASE_URL=""
ENV AWS_REGION="us-east-1"

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
