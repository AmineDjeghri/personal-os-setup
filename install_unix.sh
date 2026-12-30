#!/bin/sh
set -e  # Exit on error

echo "📦 Setting up Personal OS Setup..."

# The repo's task runner is `just`. Bootstrap uv with its official installer, then install just
# with `uv tool install rust-just` (the PyPI package ships the `just` binary). Keep JUST_VERSION
# equal to the just-version pin in .github/actions/install-python-deps/action.yml.
JUST_VERSION="1.59.0"
# APM installs the agent skills; keep equal to the pin in install_windows.ps1.
APM_VERSION="1.0.2"
LOCAL_BIN="$HOME/.local/bin"
mkdir -p "$LOCAL_BIN"
case ":$PATH:" in
    *":$LOCAL_BIN:"*) ;;
    *) PATH="$LOCAL_BIN:$PATH" ;;
esac

if ! command -v uv >/dev/null 2>&1; then
    echo "🔧 'uv' not found. Installing..."
    if command -v curl >/dev/null 2>&1; then
        curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$LOCAL_BIN" sh || true
    elif command -v wget >/dev/null 2>&1; then
        wget -qO- https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$LOCAL_BIN" sh || true
    fi
    if ! command -v uv >/dev/null 2>&1; then
        echo "❌ Could not install uv (https://docs.astral.sh/uv/getting-started/installation/). Install it manually and re-run."
        exit 1
    fi
fi

if ! command -v just >/dev/null 2>&1; then
    echo "🔧 'just' not found. Installing rust-just==$JUST_VERSION with uv..."
    if ! UV_TOOL_BIN_DIR="$LOCAL_BIN" uv tool install "rust-just==$JUST_VERSION" || ! command -v just >/dev/null 2>&1; then
        echo "❌ Could not install just. Install it manually (https://just.systems/man/en/packages.html, e.g. 'brew install just') and re-run."
        exit 1
    fi
fi

if ! command -v apm >/dev/null 2>&1 && ! UV_TOOL_BIN_DIR="$LOCAL_BIN" uv tool install "apm-cli==$APM_VERSION"; then
    echo "⚠️  Could not install apm-cli==$APM_VERSION: agent skills will not be installed."
fi

if ! command -v chezmoi >/dev/null 2>&1; then
    echo "🔧 'chezmoi' not found. Installing..."
    CHEZMOI_BIN_DIR="$HOME/.local/bin"
    mkdir -p "$CHEZMOI_BIN_DIR"

    CHEZMOI_INSTALL_SCRIPT=""
    if command -v curl >/dev/null 2>&1; then
        CHEZMOI_INSTALL_SCRIPT="$(curl -fsSL https://get.chezmoi.io)" || CHEZMOI_INSTALL_SCRIPT=""
    elif command -v wget >/dev/null 2>&1; then
        CHEZMOI_INSTALL_SCRIPT="$(wget -qO- https://get.chezmoi.io)" || CHEZMOI_INSTALL_SCRIPT=""
    fi

    if [ -z "$CHEZMOI_INSTALL_SCRIPT" ]; then
        echo "⚠️  Could not download the chezmoi install script (get.chezmoi.io not reachable, or neither curl nor wget found)."
        echo "    Install it manually (https://www.chezmoi.io/install/) and re-run this script."
    else
        sh -c "$CHEZMOI_INSTALL_SCRIPT" -- -b "$CHEZMOI_BIN_DIR" || true
        if [ ! -x "$CHEZMOI_BIN_DIR/chezmoi" ]; then
            echo "⚠️  chezmoi install script ran but chezmoi wasn't found at $CHEZMOI_BIN_DIR/chezmoi."
            echo "    Install it manually (https://www.chezmoi.io/install/) and re-run this script."
        fi
    fi

    case ":$PATH:" in
        *":$CHEZMOI_BIN_DIR:"*) ;;
        *) PATH="$CHEZMOI_BIN_DIR:$PATH" ;;
    esac
fi

REPO_URL="https://github.com/AmineDjeghri/personal-os-setup.git"
FOLDER_NAME="personal-os-setup"
INSTALL_DIR="$HOME/.personal-os-setup"

echo "📦 Checking repository setup..."

REPO_ROOT=""

# If we are already inside an existing git checkout of this repo, use it in place.
if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    TOPLEVEL=$(git rev-parse --show-toplevel)
    if [ "$(basename "$TOPLEVEL")" = "$FOLDER_NAME" ]; then
        echo "✅ You are already inside the repository."
        REPO_ROOT="$TOPLEVEL"
    fi
fi

# Otherwise, install/reuse a fixed location in the user's home directory.
if [ -z "$REPO_ROOT" ]; then
    if [ -d "$INSTALL_DIR" ]; then
        echo "✅ Repository found at $INSTALL_DIR. Entering..."
    else
        echo "📂 Repository not found. Cloning into $INSTALL_DIR..."
        git clone "$REPO_URL" "$INSTALL_DIR"
    fi
    REPO_ROOT="$INSTALL_DIR"
fi

cd "$REPO_ROOT"

echo "⬇️ Pulling..."
git pull --ff-only
# Log everything to a timestamped file inside .logs/
mkdir -p .logs
LOGFILE=".logs/install_$(date +%Y%m%d_%H%M%S).log"
echo "📝 Logging to: $LOGFILE"

link_command() {
    VENV_BIN="$REPO_ROOT/.venv/bin/personal-os-setup"
    if [ ! -x "$VENV_BIN" ]; then
        return
    fi
    LOCAL_BIN="$HOME/.local/bin"
    mkdir -p "$LOCAL_BIN"
    ln -sf "$VENV_BIN" "$LOCAL_BIN/personal-os-setup"
    echo "🔗 Linked personal-os-setup -> $LOCAL_BIN/personal-os-setup"
    case ":$PATH:" in
        *":$LOCAL_BIN:"*) ;;
        *)
            echo "⚠️  $LOCAL_BIN is not on your PATH. Add it to your shell profile to run 'personal-os-setup' from anywhere:"
            echo "    export PATH=\"$LOCAL_BIN:\$PATH\""
            ;;
    esac
}

run_logged() (
    INSTALL_STATUS_FILE=$(mktemp)
    trap 'rm -f "$INSTALL_STATUS_FILE"' 0
    # POSIX sh reports only tee's status for a pipeline. Save the command's status separately.
    if (
        set +e
        "$@"
        INSTALL_COMMAND_STATUS=$?
        printf '%s\n' "$INSTALL_COMMAND_STATUS" > "$INSTALL_STATUS_FILE"
        exit "$INSTALL_COMMAND_STATUS"
    ) 2>&1 | tee -a "$LOGFILE"; then
        INSTALL_LOG_STATUS=0
    else
        INSTALL_LOG_STATUS=$?
    fi
    INSTALL_COMMAND_STATUS=$(cat "$INSTALL_STATUS_FILE")
    [ -n "$INSTALL_COMMAND_STATUS" ] || exit 1
    [ "$INSTALL_COMMAND_STATUS" -eq 0 ] || exit "$INSTALL_COMMAND_STATUS"
    exit "$INSTALL_LOG_STATUS"
)

run_logged just install-prod
link_command

if [ "${PERSONAL_OS_SETUP_SKIP_RUN:-}" = "1" ]; then
    echo "✅ Installed (PERSONAL_OS_SETUP_SKIP_RUN=1: not starting the app)."
    exit 0
fi

# NOTE: The UI requires a real TTY. Piping stdout through `tee` makes stdout a pipe
# and can break terminal ioctls. We only use `tee` for non-interactive steps.
if [ -t 1 ]; then
  if command -v script >/dev/null 2>&1; then
    OS_NAME=$(uname -s 2>/dev/null)
    if [ "$OS_NAME" = "Darwin" ]; then
      # macOS: script logfile command [args...]
      script -q -a "$LOGFILE" just run
    else
      # Linux and others: script -c "command" logfile
      script -q -a -e -c "just run" "$LOGFILE"
    fi
  else
    echo "⚠️  'script' not found; running UI without logging to preserve TTY."
    just run
  fi
else
  run_logged just run
fi
