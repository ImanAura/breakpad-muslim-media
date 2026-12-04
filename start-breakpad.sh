#!/usr/bin/env bash
# Breakpad Muslim Media: starts Breakpad and opens it in your browser (Linux and macOS).
# Keep this window open while you use Breakpad; close it (or press Ctrl+C) to stop it.
set -e
cd "$(dirname "$0")/backend"
URL="http://localhost:8000"

find_uv() {
  command -v uv 2>/dev/null && return
  for p in "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do [ -x "$p" ] && echo "$p" && return; done
  return 1
}
is_up() { (exec 3<>/dev/tcp/127.0.0.1/8000) 2>/dev/null; }
open_browser() {
  if [ "$(uname)" = "Darwin" ]; then open "$URL"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true
  fi
}

if is_up; then
  echo "Breakpad is already running: $URL"
  open_browser
  exit 0
fi

UV="$(find_uv || true)"
if [ -z "$UV" ]; then
  echo "First start: installing uv (the free tool that runs Breakpad and installs Python for it)..."
  if command -v curl >/dev/null 2>&1; then curl -LsSf https://astral.sh/uv/install.sh | sh
  elif command -v wget >/dev/null 2>&1; then wget -qO- https://astral.sh/uv/install.sh | sh
  else echo "Please install curl or wget, or uv from https://docs.astral.sh/uv/, then try again."; exit 1
  fi
  UV="$(find_uv || true)"
  if [ -z "$UV" ]; then echo "Could not install uv. Install it from https://docs.astral.sh/uv/ and run this again."; exit 1; fi
fi

echo "Starting Breakpad. The first start takes a few minutes; your browser opens when it is ready."
( for _ in $(seq 1 600); do
    if is_up; then
      open_browser
      echo
      echo "Breakpad is open at $URL. Keep this window open while you use it; close it to stop Breakpad."
      break
    fi
    sleep 2
  done ) &
exec "$UV" run uvicorn breakpad.main:app --host 127.0.0.1 --port 8000
