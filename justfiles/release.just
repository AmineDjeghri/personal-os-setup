# Release: release logic is shared by manual releases and the main/dev workflow.

# Report whether a release can run: branch, tree, origin sync, tag, GitHub release
[group('release')]
release-status:
    @uv run --no-sync python scripts/release_status.py

# Version/tag/push from main/dev; build and smoke-check before publishing the tag
[group('release')]
release-version:
    @bash scripts/release.sh version

# Validate the clean tagged checkout and assets, then upload the pair (replacing same-named files)
[group('release')]
release-assets:
    @bash scripts/release.sh assets

# Version and verify artifacts, then finish or recover GitHub publication
[group('release')]
release:
    @bash scripts/release.sh release
