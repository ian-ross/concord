mod dev 'scripts/dev.just'

test:
  uv run pytest

coverage:
  uv run pytest --cov=concord --cov-report=html
  xdg-open "{{justfile_directory()}}/htmlcov/index.html"
