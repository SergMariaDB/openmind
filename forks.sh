#!/bin/sh
# Usage: [FORKS_REMOTE=url] forks.sh [url]
# Precedence: URL argument > FORKS_REMOTE > origin. Print sorted public owner/repo names.
SCRIPT_DIR=$(dirname "$0")
remote=${1:-${FORKS_REMOTE:-$(git -C "$SCRIPT_DIR" remote get-url origin)}} || exit 1

if [ "$("$SCRIPT_DIR/hostname.sh" "$remote")" = github.com ]; then
    if [ "${remote#git@}" != "$remote" ]; then
        path=${remote#*:}     # git@github.com:owner/repo
    else
        path=${remote#*://}   # drop scheme
        path=${path#*/}      # drop authority
    fi
    path=${path%/}
    path=${path%.git}
else
    echo "Expected a GitHub remote" >&2
    exit 1
fi
if echo "$path" | grep -Eq '^[A-Za-z0-9-]+/[A-Za-z0-9_.-]+$'; then
    response=$(curl -fsSL "https://api.github.com/repos/$path/forks?per_page=100") || exit 1
    printf '%s\n' "$response" | sed -n 's/.*"full_name": *"\([^"]*\)".*/\1/p' | sort
else
    echo "Expected a GitHub owner and repository" >&2
    exit 1
fi
