# Build static frontend files. The backend serves them from the same origin, so the API base URL
# is relative (the backend runs with API_PREFIX=/api).
FROM node:26-alpine AS builder

WORKDIR /app

ENV NODE_ENV=production

COPY frontend .

RUN apk add pnpm && \
    CI=true pnpm install && \
    VITE_API_BASE_URL=/api pnpm build

# Build backend image that also serves frontend (stored in `/app/frontend-dist`)
FROM python:3.14-alpine3.22
COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /uvx /bin/

RUN rm -rf /var/cache/apk/*

COPY backend /app
WORKDIR /app
RUN mkdir -p static

# -- Install dependencies:
RUN addgroup --system bracket && \
    adduser --system bracket --ingroup bracket && \
    chown -R bracket:bracket /app
USER bracket

RUN uv sync --no-dev --locked

COPY --from=builder /app/dist /app/frontend-dist

EXPOSE 8400

HEALTHCHECK --interval=3s --timeout=5s --retries=10 \
    CMD wget -O /dev/null "http://0.0.0.0:8400${API_PREFIX}/ping"

CMD [ \
    "uv", \
    "run", \
    "--no-dev", \
    "--locked", \
    "--", \
    "gunicorn", \
    "-k", \
    "uvicorn.workers.UvicornWorker", \
    "bracket.app:app", \
    "--bind", \
    "0.0.0.0:8400", \
    "--workers", \
    "1" \
]
