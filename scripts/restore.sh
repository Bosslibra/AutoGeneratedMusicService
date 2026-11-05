#!/usr/bin/env sh
# Restore a backup: scripts/restore.sh backups/agms-XXXX.tar.gz  (replaces ./data)
set -eu
cd "$(dirname "$0")/.."
[ $# -eq 1 ] || { echo "usage: $0 backups/agms-XXXX.tar.gz"; exit 1; }
docker compose stop app
[ -d data ] && mv data "data.before-restore-$(date +%Y%m%d-%H%M%S)"
tar -xzf "$1"
docker compose start app
echo "Restored from $1 (previous data kept in data.before-restore-*)"
