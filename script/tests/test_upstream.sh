#!/bin/sh
set -eu
script=$(dirname "$0")/../../upstream.sh
unset FORK BRANCH PUBLISH
# Show exactly what the scanner receives, without publishing.
python3() { echo "$(cat) $BRANCH $PUBLISH"; }
export FORK=a/repo BRANCH=feature
[ "$(. "$script")" = 'a/repo feature 0' ]
set -- b/repo other
export PUBLISH=1
[ "$(. "$script")" = 'b/repo other 1' ]
export PUBLISH=0
# Invalid settings fail with diagnostics and empty stdout.
reject() {
    if output=$("$script" "$@" 2>/dev/null); then exit 1; fi
    [ -z "$output" ]
    message=$("$script" "$@" 2>&1 >/dev/null) || [ -n "$message" ]
}
reject a b c
PUBLISH=yes reject
unset FORK
reject
export FORK=a/repo
unset BRANCH
reject
