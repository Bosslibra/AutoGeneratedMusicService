#!/usr/bin/env sh
# Backup DB + media into backups/agms-YYYYMMDD-HHMMSS.tar.gz (stops the app briefly for a consistent copy).
set -eu
cd "$(dirname "$0")/.."
mkdir -p backups
out="backups/agms-$(date +%Y%m%d-%H%M%S).tar.gz"
docker compose stop app
tar -czf "$out" data
docker compose start app
echo "Backup written to $out"
