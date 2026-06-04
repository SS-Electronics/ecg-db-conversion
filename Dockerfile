# ecg-db-conversion service image.
# Needs poppler (PDF -> image) and, optionally, tesseract (OCR metadata).
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# System deps:
#   poppler-utils  -> pdf2image needs `pdftoppm`
#   tesseract-ocr  -> optional OCR metadata extraction
#   libgl1/libglib -> OpenCV runtime libs (even for -headless wheel)
RUN apt-get update && apt-get install -y --no-install-recommends \
        poppler-utils \
        tesseract-ocr \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install deps first for layer caching.
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --upgrade pip && pip install ".[ocr]"

# Runtime data dir (mount a volume here in production).
ENV ECG_DATA_DIR=/data
RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8800

# Single worker process; concurrency inside the app is governed by
# ECG_WORKER_CONCURRENCY so CV load stays bounded on a shared host.
CMD ["uvicorn", "ecg_db_conversion.api.app:app", "--host", "0.0.0.0", "--port", "8800"]
