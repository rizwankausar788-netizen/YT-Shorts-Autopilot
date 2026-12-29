# Multi-stage single-container build for YT Shorts Autopilot
FROM node:22-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app

# Install ffmpeg + DejaVu fonts for thumbnails/captions
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
    ffmpeg \
    fonts-dejavu-core \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r ./backend/requirements.txt kaggle

COPY backend/app ./backend/app
COPY kaggle_engine ./kaggle_engine
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

ENV DATA_DIR=/data
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/backend:/app

RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --app-dir backend"]
