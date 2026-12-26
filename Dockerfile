# The public demo: the page, the server and data/demo, which has no review text.
FROM node:24-slim AS page
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MALLOC_ARENA_MAX=2 \
    LAPTOPIQ_DATA=/app/data/demo LAPTOPIQ_MODEL_DIR=/app/model FORWARDED_ALLOW_IPS=*
WORKDIR /app/backend
COPY backend/pyproject.toml ./
COPY backend/laptopiq ./laptopiq
RUN pip install --no-cache-dir -e . \
 && python -c "from laptopiq.search.vectors import FastEmbedder; FastEmbedder(download=True)"
COPY --from=page /app/frontend/dist /app/frontend/dist
COPY data/demo /app/data/demo
RUN useradd --no-create-home app && chown -R app /app/model
USER app
CMD ["sh", "-c", "exec python -m laptopiq.api --host 0.0.0.0 --port ${PORT:-8000}"]
