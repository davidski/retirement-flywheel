tailwind := "v4.3.5"
tailwind_sha := "f3f4f5d1727e2b693b8f1c9a1492b5dd87008c86ea286bee1589cb458e6235fc"  # macOS arm64; other platforms: update both

# List the recipes
default:
    @just --list

# Run the test suite
test:
    uv run pytest

# Check lint and formatting with ruff
lint:
    uv run ruff check .
    uv run ruff format --check .

# Start the web app (flywheel --port N --no-browser)
run *args:
    uv run flywheel {{args}}

# Fetch the pinned standalone Tailwind CLI into .tools/ (once). Linux and Intel macOS: change the asset name and sha.
setup:
    mkdir -p .tools
    curl -fsSL -o .tools/tailwindcss https://github.com/tailwindlabs/tailwindcss/releases/download/{{tailwind}}/tailwindcss-macos-arm64
    echo "{{tailwind_sha}}  .tools/tailwindcss" | shasum -a 256 -c -
    chmod +x .tools/tailwindcss

# Rebuild flywheel/app/static/app.css (committed). Add --watch while editing templates.
css *args:
    .tools/tailwindcss -i flywheel/app/static/input.css -o flywheel/app/static/app.css --minify {{args}}

# Refresh the README screenshots (docs/images) from the shipped example; needs Google Chrome
screenshots:
    uv run --with playwright python tests/external/screenshots.py

# Compare federal tax against PolicyEngine-US on N seeded synthetic households (docs/VALIDATION.md)
[arg('n', long='n')]
[arg('seed', long='seed')]
validate-pe n="300" seed="2026":
    uv run --with policyengine-us python tests/external/policyengine_compare.py {{n}} {{seed}}
