#!/usr/bin/env bash
# Termux, Linux, macOS
set -e
command -v pkg >/dev/null && pkg install -y python git </dev/null
DIR="$HOME/open-coding-lite"
[ -d "$DIR" ] || git clone https://github.com/RC7-scripter/Opencoding-Lite-UwU4 "$DIR" </dev/null
BIN="${PREFIX:+$PREFIX/bin}"; BIN="${BIN:-$HOME/.local/bin}"; mkdir -p "$BIN"
rm -f "$BIN/ocl"
PY="$(command -v python3 || command -v python)"
printf '#!/bin/sh\nexec "%s" "%s/ocl.py" "$@"\n' "$PY" "$DIR" > "$BIN/ocl"
chmod +x "$BIN/ocl"
echo "Done. Run: ocl   (if not found, add $BIN to PATH)"
