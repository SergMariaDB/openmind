#!/bin/sh
set -eu
script=$(dirname "$0")/../../eligible.sh
unset COMPARE
ready='{"ahead_by":1,"behind_by":0,"files":[{"filename":"AGENTS.md"}]}'
[ "$(echo "$ready" | "$script")" = 'Ready for PR' ]
[ "$(echo "$ready" | COMPARE=/dev/stdin "$script")" = 'Ready for PR' ]
[ "$(echo "$ready" | COMPARE=missing "$script" /dev/stdin)" = 'Ready for PR' ]
[ -z "$(echo '{"ahead_by":0}' | "$script")" ]
[ "$(echo '{"ahead_by":1,"behind_by":0,"files":[{"filename":"ci.yml"}]}' | "$script")" = 'Manual review (protected path)' ]
if echo invalid | "$script" 2>/dev/null; then exit 1; fi
