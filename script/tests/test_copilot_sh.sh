#!/bin/bash

set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

bash -n "$ROOT/copilot.sh"
cat > "$TMP_DIR/copilot" <<'EOF'
#!/bin/sh
echo "$0" > "$COPILOT_TEST_LOG.path"
printf '%s\n' "$PWD" "$@" > "$COPILOT_TEST_LOG"
EOF
chmod +x "$TMP_DIR/copilot"

(
    cd "$TMP_DIR"
    PATH="$TMP_DIR:$PATH" COPILOT_TEST_LOG="$TMP_DIR/log" "$ROOT/copilot.sh" --version "value with spaces"
)
printf '%s\n' "$ROOT" "--version" "value with spaces" > "$TMP_DIR/expected"
cmp "$TMP_DIR/expected" "$TMP_DIR/log"

for tool in uname sw_vers vtool npm
do
    cat > "$TMP_DIR/$tool" <<'EOF'
#!/bin/sh
case "${0##*/}" in
    uname) if [ "$1" = -m ]; then echo x86_64; else echo Darwin; fi ;;
    npm)
        echo install >> "$COPILOT_PREFIX/installs"
        mkdir -p "$3/node_modules/.bin"
        ln -s /usr/bin/true "$3/node_modules/.bin/node"
        ln -s "$COPILOT_PREFIX/copilot" "$3/node_modules/.bin/copilot"
        ;;
    sw_vers) echo "$HOST_VERSION" ;;
    vtool) echo "minos 13.10.1" ;;
esac
EOF
    chmod +x "$TMP_DIR/$tool"
done

export COPILOT_PREFIX="$TMP_DIR" PATH="$TMP_DIR:$PATH" COPILOT_TEST_LOG="$TMP_DIR/launched"
for version in 12.7.6 13.9 13.10
do
    HOST_VERSION="$version" "$ROOT/copilot.sh" "$version" "two words"
    grep -Fx "$version" "$COPILOT_TEST_LOG"
    grep -F "/node_modules/.bin/copilot" "$COPILOT_TEST_LOG.path"
    grep -Fx "two words" "$COPILOT_TEST_LOG"
done
test "$(cat "$TMP_DIR/installs")" = install
for version in 13.10.1 13.10.2 14.0
do
    HOST_VERSION="$version" "$ROOT/copilot.sh" "$version"
    grep -Fx "$TMP_DIR/copilot" "$COPILOT_TEST_LOG.path"
    grep -Fx "$version" "$COPILOT_TEST_LOG"
done

echo "copilot.sh smoke checks passed"
