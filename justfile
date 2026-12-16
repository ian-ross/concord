mod dev 'scripts/dev.just'

db-migrate:
  uv --directory packages/storage-local run alembic upgrade head

test:
  uv run pytest

coverage:
  uv run pytest --cov=concord --cov-report=html
  xdg-open "{{justfile_directory()}}/htmlcov/index.html"
