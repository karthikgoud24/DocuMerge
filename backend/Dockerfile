FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer fonts-liberation     && rm -rf /var/lib/apt/lists/*     && useradd --create-home --uid 10001 app
WORKDIR /app
COPY pyproject.toml .
COPY documerge ./documerge
RUN pip install --no-cache-dir .
RUN mkdir -p /data && chown -R app:app /app /data
USER app
ENV DATA_DIR=/data
EXPOSE 8000
CMD ["uvicorn", "documerge.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
