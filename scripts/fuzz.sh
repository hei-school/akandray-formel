#!/usr/bin/env bash
# Fuzzing Atheris du lecteur Vola, dans un conteneur Linux (amd64 : roues Atheris disponibles).
set -euo pipefail
cd "$(dirname "$0")/.."
RUNS="${1:-100000}"
docker run --rm --platform linux/amd64 -v "$PWD/src:/w/src:ro" -v "$PWD/fuzz:/w/fuzz" -w /w python:3.11-slim \
  sh -c "pip install -q atheris==2.3.0 && python fuzz/fuzz_vola.py -atheris_runs=$RUNS fuzz/corpus"
