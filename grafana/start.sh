#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

OWMB_UID=$(id -u)
OWMB_GID=$(id -g)
OWMB_STATE_DIR=$(python3 -B -c 'from tools.default import STATE_DIR; print(STATE_DIR)')
export OWMB_UID OWMB_GID OWMB_STATE_DIR

case "$OWMB_STATE_DIR" in
    /*) ;;
    *)
        echo 'ERROR: OWMB_STATE_DIR must be an absolute path' >&2
        exit 1
        ;;
esac

compose() {
    docker compose -f grafana/compose.yaml "$@"
}

case "${1:-start}" in
    start)
        if [ "$OWMB_UID" -eq 0 ]; then
            echo 'ERROR: run as the user owning the traffic database, not root' >&2
            exit 1
        fi
        umask 077
        mkdir -p "$OWMB_STATE_DIR/traffic" "$OWMB_STATE_DIR/grafana-data"
        db=$OWMB_STATE_DIR/traffic/traffic.sqlite
        if [ ! -e "$db" ]; then
            python3 -B - "$db" <<'PYTHON'
import sys

from tools.traffic import open_db

open_db(sys.argv[1]).close()
PYTHON
        fi
        if [ ! -r "$db" ] || [ ! -w "$OWMB_STATE_DIR/grafana-data" ]; then
            echo "ERROR: check permissions on $db and $OWMB_STATE_DIR/grafana-data" >&2
            exit 1
        fi
        compose up -d
        bind=${OWMB_GRAFANA_BIND:-0.0.0.0}
        port=${OWMB_GRAFANA_PORT:-3000}
        if [ "$bind" = 0.0.0.0 ]; then
            echo "Grafana: http://$(hostname):$port (or use the host LAN IP)"
        else
            echo "Grafana: http://$bind:$port"
        fi
        echo 'Anonymous Viewer access is enabled; admin login remains admin / admin.'
        echo 'Change the admin password. Logs: ./grafana/start.sh logs'
        ;;
    stop)
        compose stop
        ;;
    status)
        compose ps
        ;;
    logs)
        compose logs -f grafana
        ;;
    *)
        echo "Usage: $0 [start|stop|status|logs]" >&2
        exit 2
        ;;
esac
