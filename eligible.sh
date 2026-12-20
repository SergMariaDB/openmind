#!/bin/sh
# Usage: [COMPARE=file] eligible.sh [file]
# Read GitHub compare JSON from a file argument, COMPARE or stdin.
# Print the PR decision or nothing for an unchanged branch.
COMPARE=${1:-${COMPARE:-}}
if [ -n "$COMPARE" ]; then
    exec < "$COMPARE"
fi
exec python3 -c '
import json, sys

def classify(files):
    if not files or len(files) >= 300:
        return "Manual review (incomplete diff)"
    reasons = set()
    for file in files:
        for path in {file["filename"], file.get("previous_filename", file["filename"])}:
            parts = path.split("/")
            if (path.endswith((".yml", ".yaml", ".env", ".sh")) or parts[-1].startswith(".env.")
                    or parts[0] in ("cmake", "utils", ".github")):
                reasons.add("protected path")
            if {"test", "tests"}.intersection(parts[:-1]):
                if file.get("deletions") or file.get("previous_filename") or "patch" not in file:
                    reasons.add("test deletion, move or unknown diff")
    return "Manual review (" + ", ".join(sorted(reasons)) + ")" if reasons else "Ready for PR"


try:
    diff = json.load(sys.stdin)
except ValueError as error:
    sys.exit(f"Expected GitHub compare JSON: {error}")
if diff["ahead_by"]:
    if diff["behind_by"] or diff["ahead_by"] != 1:
        print("Manual review (rebase to one commit)")
    else:
        print(classify(diff["files"]))
'
