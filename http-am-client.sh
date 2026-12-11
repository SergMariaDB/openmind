#!/bin/sh
# git diff | ./http-am-client.sh [branch]
# ./http-am-client.sh branch commit
PATCH_CONFIG=${PATCH_CONFIG:-$HOME/.config/openmind/upstream}
PATCH_URL=${PATCH_URL:-$(cat "$PATCH_CONFIG/url")}
PATCH_BRANCH=${1:-${PATCH_BRANCH:-}}
set -e
if [ -n "$PATCH_BRANCH" ]; then
    git check-ref-format "refs/heads/$PATCH_BRANCH"
fi
if [ "$#" -eq 2 ]; then
    commit=$(git rev-parse --verify --end-of-options "$2^{commit}")
    set -- git format-patch -1 --stdout --no-signature "$commit"
elif [ "$#" -le 1 ]; then
    set -- cat
else
    exit 2
fi
"$@" | curl -q --proto '=https' --silent --show-error --fail-with-body \
    --connect-timeout 15 --cacert "$PATCH_CONFIG/server.crt" \
    --header "@$PATCH_CONFIG/authorization" --header "X-Patch-Branch: $PATCH_BRANCH" \
    --header 'Content-Type: application/octet-stream' --data-binary @- -- "$PATCH_URL"
