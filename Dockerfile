FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Create non-root runtime user
RUN addgroup --system cartpilot && adduser --system --ingroup cartpilot cartpilot

COPY pyproject.toml README.md ./
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
COPY infrastructure/entrypoint.sh ./infrastructure/entrypoint.sh

RUN pip install --upgrade pip && pip install . \
    && chmod +x /app/infrastructure/entrypoint.sh \
    && chown -R cartpilot:cartpilot /app

USER cartpilot

EXPOSE 8000

ENTRYPOINT ["/app/infrastructure/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

