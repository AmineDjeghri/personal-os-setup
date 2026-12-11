# Build: wheels and sdists.

# Build and verify a complete wheel/sdist pair for the current version
[group('build')]
build-package:
    @echo "{{ YELLOW }}=========> Building python package and wheel...{{ NC }}"
    @uv build --clear
    @uv run --no-sync python scripts/check_artifacts.py
