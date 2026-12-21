#!/bin/sh
# Exercise the client offline. Keep credentials and network access out of the test.
set -eu
script=`dirname "$0"`/../../submit.sh
export PATCH_CONFIG=/unused UPSTREAM_SERVER= PATCH_URL= PATCH_COMMIT= PATCH_EXPECTED= PATCH_BRANCH=
sha=0123456789012345678901234567890123456789
url=https://github.com/example/repo/commit/$sha

cat() {
    if [ "${1:-}" = "$PATCH_CONFIG/url" ]; then
        echo https://default.example/
    else
        command cat "$@"
    fi
}
git() {
    if [ "$1" = format-patch ]; then
        [ "$*" = "format-patch -1 --stdout --no-signature $(command git rev-parse HEAD)" ] || exit 1
        echo mail
    else
        command git "$@"
    fi
}
curl() {
    args=`printf '%s\n' "$@"`
    [ "$(echo "$args" | tail -n 1)" = "$server/branches" ] || exit 1
    if [ "${server#http://}" != "$server" ]; then
        echo "$args" | grep -Fxq '=http' || exit 1
        if echo "$args" | grep -Ei 'authorization|cacert|X-Patch|Content-Encoding|/unused'; then exit 1; fi
    else
        echo "$args" | grep -Fxq '=https' || exit 1
        echo "$args" | grep -Fxq "$PATCH_CONFIG/server.crt" || exit 1
        echo "$args" | grep -Fxq "@$PATCH_CONFIG/authorization" || exit 1
        echo "$args" | grep -Fxq "X-Patch-Branch: $PATCH_BRANCH" || exit 1
        echo "$args" | grep -Fxq "X-Patch-Expected: $PATCH_EXPECTED" || exit 1
    fi
    [ "$(cat)" = "$body" ] || exit 1
    printf '%s\n%s\n' "$reply" "$status"
}
server=https://default.example body=diff reply=$url status=200
[ "$(echo diff | ( . "$script" ))" = "$url" ]
server=https://legacy.example
PATCH_URL=$server
[ "$(echo diff | ( . "$script" ))" = "$url" ]
server=https://override.example/path
UPSTREAM_SERVER=$server PATCH_BRANCH=feature PATCH_EXPECTED=$sha PATCH_COMMIT=HEAD
body=mail
reply="503: Service Unavailable$url"
[ "$(. "$script")" = "$url" ]

reject() {
    if output=$( ( . "$script" ) 2>/dev/null); then exit 1; fi
    [ -z "$output" ]
}
status=422
reject
status=200 reply=invalid
reject
reply=$url PATCH_EXPECTED=invalid
reject
PATCH_EXPECTED=$sha PATCH_BRANCH=
reject
PATCH_EXPECTED= PATCH_BRANCH='bad name'
reject

server=http://example.test UPSTREAM_SERVER=http://example.test/ PATCH_COMMIT= PATCH_BRANCH= body=diff
status=202 reply=${sha}012345678901234567890123
[ "$(echo diff | ( . "$script" ))" = "$server/branches/$reply" ]
PATCH_BRANCH=feature
reject
PATCH_BRANCH= UPSTREAM_SERVER=http://user:pw@example.test
reject
UPSTREAM_SERVER=file:///example
reject
