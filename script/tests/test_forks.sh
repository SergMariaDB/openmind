#!/bin/sh
set -eu
root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
unset FORKS_REMOTE
# Source with the script's own $0 and offline Git and GitHub responses.
check() {
    sh -c '
        git() { echo https://github.com/a/repo; }
        curl() {
            [ "$2" = "https://api.github.com/repos/a/repo/forks?per_page=100" ] || exit 1
            echo "{\"full_name\": \"z/repo\"}"
            echo "{\"full_name\": \"b/repo\"}"
        }
        . "$0"
    ' "$root/forks.sh" "$@"
}
expected='b/repo
z/repo'
[ "$(check)" = "$expected" ]
[ "$(FORKS_REMOTE=git@github.com:a/repo.git check)" = "$expected" ]
[ "$(FORKS_REMOTE=invalid check https://GitHub.com/a/repo/)" = "$expected" ]
[ "$(check ssh://git@github.com:22/a/repo.git)" = "$expected" ]
for url in https://github.com.evil/a/repo https://github.com/a https://github.com/a/repo/x; do
    if check "$url" 2>/dev/null; then exit 1; fi
done
