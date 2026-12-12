set working-directory := ".."

hatchet-start:
   env \
       -u HATCHET_CLIENT_TOKEN \
       -u HATCHET_CLIENT_API_URL \
       -u HATCHET_CLIENT_SERVER_URL \
       -u HATCHET_CLIENT_HOST_PORT \
       -u HATCHET_CLIENT_TENANT_ID \
       -u HATCHET_CLIENT_TLS_STRATEGY \
       uv run hatchet server start \
          --disable-auth \
          --dashboard-port 8888 \
          --grpc-port 7077

hatchet-stop:
  uv run hatchet server stop

db-reset:
  psql -U postgres -f scripts/reset-dev-db

worker:
  uv run --package concord-worker concord-worker

pyright:
  uv run pyright

ruff:
  uv run ruff check

ruff-fix:
  uv run ruff check --fix
