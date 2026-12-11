#!/usr/bin/env bash
# Build the web app on the laptop and copy it to the Pi.
#   pi/deploy_web.sh [pi@10.43.0.1]
set -euo pipefail
TARGET="${1:-pi@10.43.0.1}"
cd "$(dirname "$0")/.."

echo "== building web app"
( cd web && npm run build )

echo "== copying to $TARGET"
rsync -av --delete --exclude cache web/dist/ "$TARGET:/var/www/leuchtfeuer/"

echo "done. Open http://10.42.0.1 on a phone joined to LEUCHTFEUER-HILFE."
