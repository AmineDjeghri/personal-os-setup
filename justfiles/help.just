# Help: list the available recipes.

# List the available recipes (default recipe)
[default]
[group('help')]
default:
    @just --list

alias help := default

# Show the available recipes, then report completion
[group('help')]
all: default
    @echo "{{ GREEN }}all complete{{ NC }}"
