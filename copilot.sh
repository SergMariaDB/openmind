#!/bin/sh

SCRIPT_DIR=$(dirname "$0") || exit 1
SCRIPT_DIR=$(CDPATH='' cd "$SCRIPT_DIR" && pwd) || exit 1
OS="$(uname -s 2>/dev/null || printf 'Unknown')"
COPILOT_PREFIX="${COPILOT_PREFIX:-$HOME/.local}"
COPILOT_CMD=copilot

resolve_copilot() {
    if command -v "$COPILOT_CMD" >/dev/null 2>&1; then
        return 0
    fi

    case "$OS" in
        MINGW*|MSYS*|CYGWIN*)
            if [ -n "${LOCALAPPDATA:-}" ] && command -v cygpath >/dev/null 2>&1; then
                COPILOT_PATH="$(cygpath -u "$LOCALAPPDATA/GitHubCopilotCLI/copilot.exe")" || return 1
                if [ -f "$COPILOT_PATH" ]; then
                    COPILOT_CMD="$COPILOT_PATH"
                    return 0
                fi
            fi
            ;;
        Darwin*|Linux*)
            COPILOT_PATH="$COPILOT_PREFIX/bin/copilot"
            if [ -x "$COPILOT_PATH" ]; then
                COPILOT_CMD="$COPILOT_PATH"
                return 0
            fi
            ;;
    esac

    return 1
}

if ! resolve_copilot; then
    case "$OS" in
        MINGW*|MSYS*|CYGWIN*)
            if command -v winget >/dev/null 2>&1; then
                winget install --id GitHub.Copilot --exact --accept-source-agreements --accept-package-agreements
            elif command -v npm >/dev/null 2>&1; then
                npm install -g @github/copilot
            else
                printf 'Windows Copilot installation requires WinGet or npm.\n' >&2
                exit 1
            fi
            ;;
        Darwin*|Linux*)
            COPILOT_BIN="$COPILOT_PREFIX/bin"
            if command -v curl >/dev/null 2>&1; then
                COPILOT_INSTALLER=$(curl -fsSL https://gh.io/copilot-install) &&
                    printf '%s\n' "$COPILOT_INSTALLER" | PREFIX="$COPILOT_PREFIX" PATH="$COPILOT_BIN:$PATH" bash
                COPILOT_CMD="$COPILOT_BIN/copilot"
            elif command -v wget >/dev/null 2>&1; then
                COPILOT_INSTALLER=$(wget -qO- https://gh.io/copilot-install) &&
                    printf '%s\n' "$COPILOT_INSTALLER" | PREFIX="$COPILOT_PREFIX" PATH="$COPILOT_BIN:$PATH" bash
                COPILOT_CMD="$COPILOT_BIN/copilot"
            elif command -v brew >/dev/null 2>&1; then
                brew install --cask copilot-cli
            elif command -v npm >/dev/null 2>&1; then
                npm install -g @github/copilot
            else
                printf 'Copilot installation requires curl, wget, Homebrew, or npm.\n' >&2
                exit 1
            fi
            ;;
        *)
            printf 'Unsupported operating system: %s\n' "$OS" >&2
            exit 1
            ;;
    esac
fi

if ! resolve_copilot; then
    printf 'Copilot executable not found: %s\n' "$COPILOT_CMD" >&2
    exit 1
fi

if [ "$OS" = Darwin ]; then
    macos=$(sw_vers -productVersion)
    minimum=$(vtool -arch "$(uname -m)" -show-build "$(command -v "$COPILOT_CMD")" 2>/dev/null |
        awk '$1 == "minos" {print $2; exit}')
    if [ -n "$minimum" ] && [ -n "$macos" ] &&
        awk -v host="$macos" -v minimum="$minimum" 'BEGIN {
            split(host, h, /[.]/)
            split(minimum, m, /[.]/)
            for (i = 1; i <= 3; i++)
                if (h[i]+0 != m[i]+0) exit (h[i]+0 > m[i]+0)
            exit 1
        }'
    then
        # 1.0.63 is the last stable npm package containing the JavaScript CLI.
        arch=$(uname -m)
        if [ "$arch" = x86_64 ]; then
            arch=x64
        fi
        fallback="$COPILOT_PREFIX/share/copilot-fallback"
        bin="$fallback/node_modules/.bin"
        COPILOT_CMD="$bin/copilot"
        if [ ! -x "$COPILOT_CMD" ] || [ ! -x "$bin/node" ]; then
            npm install --prefix "$fallback" --omit=optional --ignore-scripts --no-audit --no-fund \
                "node-darwin-$arch@24" @github/copilot@1.0.63 >&2 || exit 1
        fi
        export PATH="$bin:$PATH"
        if ! "$COPILOT_CMD" --version >/dev/null; then
            echo "Copilot startup failed on macOS $macos. The native CLI requires macOS $minimum." >&2
            exit 1
        fi
    fi
fi

cd "$SCRIPT_DIR" &&
    exec "$COPILOT_CMD" "$@"
