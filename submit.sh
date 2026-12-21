#!/bin/sh
# git diff | UPSTREAM_SERVER=http://server submit.sh
# HTTP creates an anonymous branch. HTTPS uses the private profile.
# Prints the review URL for HTTP or the GitHub commit URL for HTTPS.
# Server precedence: UPSTREAM_SERVER > legacy PATCH_URL > PATCH_CONFIG/url.
# Keep server.crt and authorization in the matching private profile.
# PATCH_BRANCH=feature PATCH_COMMIT=HEAD submit.sh
# Set PATCH_EXPECTED to the reviewed previous fork commit to update a branch.
set -e
PATCH_CONFIG=${PATCH_CONFIG:-$HOME/.config/openmind/upstream}
PATCH_BRANCH=${PATCH_BRANCH:-}
PATCH_COMMIT=${PATCH_COMMIT:-}
PATCH_EXPECTED=${PATCH_EXPECTED:-}
UPSTREAM_SERVER=${UPSTREAM_SERVER:-${PATCH_URL:-}}
if [ -z "$UPSTREAM_SERVER" ]; then
    UPSTREAM_SERVER=`cat "$PATCH_CONFIG/url"`
fi

if [ "$#" -gt 0 ]; then
    echo "Use PATCH_BRANCH and PATCH_COMMIT or pipe a diff to submit.sh" >&2
    exit 2
fi
if [ -n "$PATCH_BRANCH" ] && ! git check-ref-format "refs/heads/$PATCH_BRANCH"
then
    echo "Invalid PATCH_BRANCH" >&2
    exit 2
fi
if [ -n "$PATCH_EXPECTED" ]; then
    : "${PATCH_BRANCH:?Set PATCH_BRANCH when updating a branch}"
    if [ "${#PATCH_EXPECTED}" -ne 40 ] || ! printf '%s\n' "$PATCH_EXPECTED" | grep -Eq '^[0-9a-f]{40}$'
    then
        echo "Expected a full previous commit ID" >&2
        exit 2
    fi
fi
if [ "${UPSTREAM_SERVER#http://}" != "$UPSTREAM_SERVER" ]; then
    if [ "${UPSTREAM_SERVER#*@}" != "$UPSTREAM_SERVER" ]; then
        echo "Use a public HTTP URL without credentials" >&2
        exit 2
    fi
    if [ -n "$PATCH_BRANCH$PATCH_EXPECTED" ]; then
        echo "HTTP submissions use server-generated branches" >&2
        exit 2
    fi
    set -- --proto '=http'
elif [ "${UPSTREAM_SERVER#https://}" != "$UPSTREAM_SERVER" ]; then
    set -- --proto '=https' --cacert "$PATCH_CONFIG/server.crt" \
        --header "@$PATCH_CONFIG/authorization" --header "X-Patch-Branch: $PATCH_BRANCH" \
        --header "X-Patch-Expected: $PATCH_EXPECTED"
else
    echo "Expected an HTTP or HTTPS server" >&2
    exit 2
fi

if [ -n "$PATCH_COMMIT" ]; then
    commit=`git rev-parse --verify --end-of-options "$PATCH_COMMIT^{commit}"`
fi
result=`(
    if [ -n "$PATCH_COMMIT" ]; then
        git format-patch -1 --stdout --no-signature "$commit"
    else
        cat
    fi
) | curl -q --globoff "$@" --silent --show-error --write-out '\n%{http_code}' \
    --retry 3 --retry-max-time 60 --connect-timeout 15 --max-time 300 \
    --header 'Content-Type: application/octet-stream' --data-binary @- -- "${UPSTREAM_SERVER%/}/branches"`

# A pipe can retain earlier HTTP error bodies when curl retries.
status=`printf '%s\n' "$result" | tail -n 1`
if [ "$status" = 202 ] && [ "$2" = '=http' ]
then
    key=`printf '%s\n' "$result" | sed -nE 's|.*([0-9a-f]{64})$|\1|p' | tail -n 1`
    echo "${UPSTREAM_SERVER%/}/branches/${key:?Unexpected review response}"
elif [ "$status" = 200 ] && [ "$2" = '=https' ]
then
    commit_url=`printf '%s\n' "$result" | sed -nE 's|.*(https://github[.]com/[^/]+/[^/]+/commit/[0-9a-f]{40})$|\1|p' | tail -n 1`
    echo "${commit_url:?Unexpected server response}"
else
    printf '%s\n' "$result" >&2
    exit 1
fi
