# Docs: build, serve and deploy the documentation.

# Build strict documentation without starting a server
[group('docs')]
docs-build:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "{{ YELLOW }}=========> Building documentation (strict)...{{ NC }}"
    site=$(mktemp -d)
    trap 'rm -rf "$site"' EXIT
    uv run --no-sync properdocs build -f properdocs.yml --strict --site-dir "$site"

# Deploy documentation locally
[group('docs')]
deploy-doc-local:
    @echo "{{ YELLOW }}Deploying documentation locally...{{ NC }}"
    @uv run --no-sync properdocs serve -f properdocs.yml

# Deploy it to the gh-pages branch in your GitHub repository (you need to setup the GitHub Pages in github settings to use the gh-pages branch)
# Deploy documentation to GitHub Pages
[group('docs')]
deploy-doc-gh:
    @echo "{{ YELLOW }}Deploying documentation in github actions..{{ NC }}"
    @uv run --no-sync properdocs gh-deploy -f properdocs.yml --strict
