hatchet-start:
  uv run hatchet server start

hatchet-stop:
  uv run hatchet server stop

db-reset:
  psql -U postgres -f scripts/reset-dev-db
