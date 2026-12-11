#!/bin/sh
# Install alongside gh.sh and script/upstream_server.py.
export PORT=${PORT:-80}
export HTTPS_PORT=${HTTPS_PORT:-443}
export BIND_HOST=${BIND_HOST:-0.0.0.0}
export PATCH_CONFIG=${PATCH_CONFIG:-$HOME/.config/openmind/upstream}
export WORKTREE=${WORKTREE:-$HOME/openmind}
export UPSTREAM_REPO=${UPSTREAM_REPO:-ohhmm/openmind}
export FORK_OWNER=${FORK_OWNER:-$(cat "$PATCH_CONFIG/owner")}
: "${FORK_OWNER:?Set FORK_OWNER to the GitHub fork owner}"
server=$(CDPATH= cd "$(dirname "$0")" && pwd) || exit 1
exec "${PYTHON:-$server/venv/bin/python}" -I "$server/script/upstream_server.py"
