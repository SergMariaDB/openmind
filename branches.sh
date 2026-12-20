#!/bin/sh
# Usage: [FORK=owner/repo] [PATTERN=glob] branches.sh [pattern ...]
# Git patterns override PATTERN. Default: all origin branches as SHA<TAB>name.
FORK=${FORK:-}
PATTERN=${PATTERN:-}
remote=${FORK:+https://github.com/$FORK.git}

if [ "$#" -eq 0 ] && [ -n "$PATTERN" ]
then
    set -- "$PATTERN"
fi
refs=$(GIT_TERMINAL_PROMPT=0 git -C "$(dirname "$0")" ls-remote --heads "${remote:-origin}" "$@") || exit 1
printf '%s\n' "$refs" | sed -n 's|[[:space:]]refs/heads/|	|p'
