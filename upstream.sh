#!/bin/sh
# Usage: [FORK=owner/repo] [BRANCH=name] upstream.sh [owner/repo branch]
# Arguments override the environment. Default: preview all forks as Markdown rows.
# PUBLISH=1 opens eligible PRs using GH_TOKEN. Only full scans update reminders.
FORK=${1:-${FORK:-}}
BRANCH=${2:-${BRANCH:-}}
PUBLISH=${PUBLISH:-0}
SCRIPT_DIR=$(dirname "$0")
set -e

if [ "$PUBLISH" != 0 ] && [ "$PUBLISH" != 1 ]
then
    echo "Expected PUBLISH=0 or PUBLISH=1" >&2
    exit 2
elif [ "$#" -gt 2 ]; then
    echo "Usage: $0 [owner/repo branch]" >&2
    exit 2
elif [ -z "$FORK" ] && [ -z "$BRANCH" ]
then
    forks=$("$SCRIPT_DIR/forks.sh" https://github.com/ohhmm/openmind)
elif [ -n "$FORK" ] && [ -n "$BRANCH" ]
then
    forks=$FORK
else
    echo "Set FORK and BRANCH together" >&2
    exit 2
fi
printf '%s' "$forks" | BRANCH="$BRANCH" PUBLISH="$PUBLISH" python3 "$SCRIPT_DIR/script/fork_reminders.py"
