FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATABASE_PATH=/data/rescueops.sqlite3
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir -p /data
COPY backend/ backend/
COPY --from=ui /ui/dist frontend/dist
CMD ["sh","-c","umask 077 && exec python -m uvicorn backend.main:app --host \"${HOST:-0.0.0.0}\" --port \"${PORT:-8000}\" --workers 1 --no-access-log"]
