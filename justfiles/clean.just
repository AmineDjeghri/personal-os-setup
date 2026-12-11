# Clean: caches and temporary files.

# Removes all unused cache entries
[group('clean')]
prune-uv:
    @echo "{{ YELLOW }}=========> Prune uv cache...{{ NC }}"
    @uv cache prune

# Removes all cache entries from the cache directory,
[group('clean')]
clean-uv-cache:
    @echo "{{ YELLOW }}=========> Cleaning uv cache...{{ NC }}"
    @uv cache clean

# Clean up cache and temp files
[group('clean')]
clean: clean-uv-cache
    #!/usr/bin/env bash
    set -euo pipefail
    echo "Cleaning up..."
    rm -rf .pytest_cache
    rm -rf .ruff_cache
    rm -rf __pycache__
    find . -type d -name "__pycache__" -exec rm -rf {} +
