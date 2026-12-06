FROM node:22-alpine AS frontend-build
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-writer fonts-liberation \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
WORKDIR /app
COPY backend/pyproject.toml ./
COPY backend/documerge ./documerge
RUN pip install --no-cache-dir .
COPY --from=frontend-build /frontend/dist /app/frontend-dist
RUN mkdir -p /data && chown -R app:app /app /data
USER app
ENV APP_ENV=production DATA_DIR=/data FRONTEND_DIST_DIR=/app/frontend-dist
EXPOSE 8000
CMD ["sh", "-c", "uvicorn documerge.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
