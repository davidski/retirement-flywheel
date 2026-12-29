test:
    uv run pytest

demo:
    uv run python -m app.demo

lint:
    uv run ruff check .
    uv run ruff format --check .
