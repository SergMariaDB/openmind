#!/bin/bash

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
bash -n "$ROOT/do.sh"
bash -n "$ROOT/harness.sh"
bash -n "$ROOT/ollama.sh"
grep -Fq 'OLLAMA_MODELS' "$ROOT/harness.sh"
grep -Fq '$OLLAMA_FALLBACK_MODELS beam:cloud qwen3.5:9b qwen3.5:4b"' "$ROOT/harness.sh" || exit 1
echo "fallback model smoke checks passed"
