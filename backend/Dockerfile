FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN useradd --create-home --uid 10001 app
COPY requirements.lock .
RUN pip install -r requirements.lock
COPY --chown=app:app . .
USER app
EXPOSE 8000
# --no-access-log: uvicorn's access log includes query strings, which can contain search terms.
# Our own structured request log records the route template only.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--proxy-headers"]
