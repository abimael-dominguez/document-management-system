#!/bin/sh
set -eu

: "${BINDEX_INTERNAL_API_HOST:=127.0.0.1}"
: "${BINDEX_INTERNAL_API_PORT:=8000}"
: "${BINDEX_INTERNAL_API_STARTUP_TIMEOUT:=60}"

echo "Starting Bindex API on ${BINDEX_INTERNAL_API_HOST}:${BINDEX_INTERNAL_API_PORT}"
uvicorn src.infrastructure.api.run:app \
    --host "$BINDEX_INTERNAL_API_HOST" \
    --port "$BINDEX_INTERNAL_API_PORT" &
api_pid="$!"

deadline=$((BINDEX_INTERNAL_API_STARTUP_TIMEOUT))
while [ "$deadline" -gt 0 ]; do
    if ! kill -0 "$api_pid" 2>/dev/null; then
        wait "$api_pid"
        exit "$?"
    fi

    if python - "$BINDEX_INTERNAL_API_HOST" "$BINDEX_INTERNAL_API_PORT" <<'PY' >/dev/null 2>&1
import sys
import urllib.request

host = sys.argv[1]
port = sys.argv[2]
with urllib.request.urlopen(f"http://{host}:{port}/health", timeout=1) as response:
    raise SystemExit(0 if response.status == 200 else 1)
PY
    then
        break
    fi

    deadline=$((deadline - 1))
    sleep 1
done

if [ "$deadline" -le 0 ]; then
    echo "Bindex API did not become ready within ${BINDEX_INTERNAL_API_STARTUP_TIMEOUT}s" >&2
    kill -TERM "$api_pid" 2>/dev/null || true
    wait "$api_pid" 2>/dev/null || true
    exit 1
fi

echo "Starting Nginx on port ${PORT:-8080}"
nginx -g "daemon off;" &
nginx_pid="$!"

shutdown() {
    kill -TERM "$api_pid" "$nginx_pid" 2>/dev/null || true
    wait "$api_pid" "$nginx_pid" 2>/dev/null || true
}

trap 'shutdown; exit 0' INT TERM

while true; do
    if ! kill -0 "$api_pid" 2>/dev/null; then
        wait "$api_pid"
        exit "$?"
    fi

    if ! kill -0 "$nginx_pid" 2>/dev/null; then
        wait "$nginx_pid"
        exit "$?"
    fi

    sleep 1
done
