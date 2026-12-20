#!/bin/sh
set -eu
script=$(dirname "$0")/../../branches.sh
unset FORK PATTERN

# Stand in for ls-remote and verify its remote and patterns.
git() {
    [ "$5" = "$expected_remote" ] && [ "${6:-}" = "$pattern" ] || return 1
    printf 'abc\trefs/heads/feature/x\n'
}

expected_remote=origin pattern=
expected=$(printf 'abc\tfeature/x')
[ "$(. "$script")" = "$expected" ]
expected_remote=https://github.com/a/repo.git pattern=main
export FORK=a/repo PATTERN=main
[ "$(. "$script")" = "$expected" ]
pattern='feature/*'
set -- "$pattern"
[ "$(. "$script")" = "$expected" ]
git() { return 1; }
if (. "$script"); then exit 1; fi
