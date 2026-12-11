# Run: start the application.

# Run the Application
[group('run')]
run:
    @echo "Starting server..."
    @uv run python src/personal_os_setup/frontend/main.py
