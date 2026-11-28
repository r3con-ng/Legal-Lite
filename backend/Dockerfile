FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-core tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 legal \
    && install -d -o legal -g legal -m 0700 /app/storage
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app backend/app
COPY backend/migrations backend/migrations
COPY alembic.ini .
COPY infra/start-api.sh infra/start-api.sh
USER legal
EXPOSE 8000
CMD ["sh", "infra/start-api.sh"]
