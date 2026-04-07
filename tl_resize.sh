#!/bin/bash
# Parameterized via env vars:
#   TL_SCALE  - ffmpeg scale filter string (default: scale=2560:-2:flags=fast_bilinear)
#   TL_QUALITY - ffmpeg -q:v value (default: 5)
IN="$1"
SCALE="${TL_SCALE:-scale=2560:-2:flags=fast_bilinear}"
QUALITY="${TL_QUALITY:-5}"
BASE=$(basename "$IN")
ffmpeg -threads 1 -i "$IN" -vf "$SCALE" -q:v "$QUALITY" "/tmp/tl_bench_scaled/${BASE}" -y 2>/dev/null
