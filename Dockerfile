# syntax=docker/dockerfile:1

ARG BUILDPLATFORM
ARG TARGETPLATFORM

FROM --platform=$BUILDPLATFORM node:20-bookworm-slim AS frontend-builder

ARG BUILDPLATFORM
ARG TARGETPLATFORM

WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
ENV VITE_API_BASE_URL=
RUN npm run build


FROM --platform=$TARGETPLATFORM python:3.12-slim AS runtime

ARG BUILDPLATFORM
ARG TARGETPLATFORM

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BUILDPLATFORM=${BUILDPLATFORM} \
    TARGETPLATFORM=${TARGETPLATFORM} \
    BINDEX_INTERNAL_API_HOST=127.0.0.1 \
    BINDEX_INTERNAL_API_PORT=8000 \
    PORT=8080

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/nginx/sites-enabled/default

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY docker/nginx.conf /etc/nginx/nginx.conf
COPY docker/entrypoint.sh /entrypoint.sh
COPY --from=frontend-builder /app/frontend/dist /usr/share/nginx/html

RUN chmod +x /entrypoint.sh \
    && mkdir -p /var/cache/nginx /var/log/nginx /run

EXPOSE 8080

CMD ["/entrypoint.sh"]
