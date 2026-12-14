FROM python:3.13.15-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --system --gid 10001 findit \
    && useradd --system --uid 10001 --gid findit --create-home findit \
    && mkdir -p /app/private_uploads \
    && chown -R findit:findit /app
COPY --chown=findit:findit app ./app

EXPOSE 8000
USER findit
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
