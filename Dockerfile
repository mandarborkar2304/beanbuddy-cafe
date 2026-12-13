# Python slim base image for fast, lightweight Cloud Run container
FROM python:3.11-slim

# Prevent Python from writing pyc files to disk and buffering stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8080

WORKDIR /app

# Install system dependencies (ca-certificates for Cloud SQL & Gemini TLS)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source code and static assets
COPY main.py .
COPY static/ static/

# Cloud Run injects PORT environment variable (defaults to 8080)
EXPOSE 8080

# Run uvicorn server binding to 0.0.0.0 and dynamically using ${PORT:-8080}
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
