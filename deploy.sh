#!/usr/bin/env bash
#
# EasyWeather web deploy script.
#
# Syncs the web/ folder to a Linux server over SSH and restarts the
# Docker container serving it. Works from Windows (Git Bash) — no rsync
# required; uses the built-in tar over an SSH pipe for a clean,
# delete-aware sync.
#
# Usage:
#   ./deploy.sh              full deploy: sync files + restart container + health check
#   ./deploy.sh --check      verify SSH connection and that the container is running
#   ./deploy.sh --restart    only restart the container (no file sync)
#
# Configuration (override via environment variables):
#   SSH_HOST      SSH host alias from ~/.ssh/config   (default: easyweather)
#   REMOTE_DIR    deployment path on the server       (default: /var/www/html/ew)
#   CONTAINER     Docker container name               (default: webserver)
#   HEALTH_URL    URL to curl after restart           (default: production URL)
#                 e.g. HEALTH_URL=http://staging/ew/ ./deploy.sh

set -euo pipefail

SSH_HOST="${SSH_HOST:-easyweather}"
REMOTE_DIR="${REMOTE_DIR:-/var/www/html/ew}"
CONTAINER="${CONTAINER:-webserver}"
HEALTH_URL="${HEALTH_URL:-https://photos.hevdev.com/ew/}"

# Resolve web/ relative to this script, so it works from any cwd.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEB_DIR="$SCRIPT_DIR/web"

log()  { printf '\033[1;34m==>\033[0m %s\n' "$1"; }
fail() { printf '\033[1;31mERROR:\033[0m %s\n' "$1" >&2; exit 1; }

check_deps() {
    command -v ssh >/dev/null 2>&1 || fail "ssh not found — install Windows OpenSSH client"
    command -v tar >/dev/null 2>&1 || fail "tar not found — required for the sync step"
    [ -d "$WEB_DIR" ] || fail "web/ folder not found at $WEB_DIR"
}

do_check() {
    log "Testing SSH connection to '$SSH_HOST'..."
    ssh -o ConnectTimeout=10 "$SSH_HOST" "echo connected: \$(hostname) — \$(uname -sr)" \
        || fail "SSH connection failed. Check ~/.ssh/config and key setup."

    log "Checking Docker container '$CONTAINER'..."
    ssh "$SSH_HOST" "docker ps --filter name=$CONTAINER --format '{{.Names}}: {{.Status}}'" \
        || fail "docker command failed on the server."
    log "OK"
}

do_sync() {
    log "Syncing web/ -> $SSH_HOST:$REMOTE_DIR ..."
    # tar pipe gives delete-aware sync semantics (like rsync --delete)
    # without needing rsync installed on Windows.
    ssh "$SSH_HOST" "mkdir -p '$REMOTE_DIR'"
    tar -czf - -C "$WEB_DIR" . | ssh "$SSH_HOST" \
        "rm -rf '$REMOTE_DIR'/* && tar -xzf - -C '$REMOTE_DIR'" \
        || fail "File sync failed."
    log "Files synced."
}

do_restart() {
    log "Restarting container '$CONTAINER'..."
    ssh "$SSH_HOST" "docker restart '$CONTAINER'" || fail "Container restart failed."
    log "Container restarted."
}

do_health_check() {
    if [ -n "$HEALTH_URL" ]; then
        log "Health check: $HEALTH_URL"
        # Give the container a moment to come up after restart.
        sleep 2
        code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$HEALTH_URL" || echo 000)"
        if [ "$code" = "200" ]; then
            log "Health check passed (HTTP $code)"
        else
            fail "Health check failed (HTTP $code) — check: ssh $SSH_HOST \"docker logs $CONTAINER --tail 20\""
        fi
    fi
}

case "${1:-deploy}" in
    --check)   check_deps; do_check ;;
    --restart) check_deps; do_restart; do_health_check ;;
    deploy)    check_deps; do_sync; do_restart; do_health_check ;;
    *)         fail "Unknown option '$1'. Use: deploy (default), --check, --restart" ;;
esac