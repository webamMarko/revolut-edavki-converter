#!/usr/bin/env bash
# Fail if the running portfolio container's /data mount is not the prod data dir.
# Guards against SAA-1199 (container recreated from dev checkout -> stale DB).
# Usage: check-deploy-mount.sh [container-name]   (run on the prod host, needs docker access)
set -euo pipefail
CONTAINER="${1:-portfolio}"
PROD="${PROD_DATA_DIR:-/home/homeassistant/revolut-edavki-converter/data}"
SRC=$(${DOCKER_CMD:-docker} inspect "$CONTAINER" --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}')
[ "$SRC" = "$PROD" ] || { echo "FAIL: /data mounted from '$SRC', expected $PROD" >&2; exit 1; }
echo "OK: /data -> $SRC"
