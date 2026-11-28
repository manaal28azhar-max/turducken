#!/usr/bin/env bash
# Set up the Turducken "kitchen" Sprite: the orchestrator that seats every
# relative in their own Sprite and serves the live dashboard on :8080.
#
# On your laptop:
#   sprite create turducken-kitchen
#   sprite console -s turducken-kitchen
# Then, inside the Sprite:
#   git clone https://github.com/<you>/turducken && cd turducken && bash scripts/kitchen.sh
set -euo pipefail

cd "$(dirname "$0")/.."
python3 -m pip install -q --break-system-packages -e . 2>/dev/null || python3 -m pip install -q -e .

if [ -z "${SPRITES_TOKEN:-}" ]; then
  echo "⚠️  SPRITES_TOKEN is not set. The kitchen needs it to create the family's Sprites."
  echo "   export SPRITES_TOKEN=...   (create one at sprites.dev/account)"
fi

echo
python3 -m turducken doctor
cat <<'EOF'

Next:
  # one dinner, live dashboard on this Sprite's URL (port 8080)
  python3 -m turducken dinner tasks/primes --serve --port 8080 --repo <you>/turducken-playground

  # the full benchmark: Turducken vs one relative alone, on all four tasks
  python3 -m turducken bench
EOF
