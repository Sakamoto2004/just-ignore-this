FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy the package source
COPY src/ ./scraper/

# Run as a non-root user for safer container execution
RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/articles_md \
    && chown -R appuser:appuser /app

USER appuser

# Default: run scraper + incremental Vector Store sync
ENTRYPOINT ["python", "-m", "scraper.main"]
CMD ["--upload-vector-store"]

