#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

OWMB_UID=$(id -u)
OWMB_GID=$(id -g)
export OWMB_UID OWMB_GID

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
        mkdir -p traffic .grafana-data
        if [ ! -e traffic/traffic.sqlite ]; then
            python3 -B - <<'PYTHON'
from tools.traffic import open_db

open_db("traffic/traffic.sqlite").close()
PYTHON
        fi
        if [ ! -r traffic/traffic.sqlite ] || [ ! -w .grafana-data ]; then
            echo 'ERROR: check permissions on traffic/traffic.sqlite and .grafana-data' >&2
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
        echo 'First login: admin / admin (change password). Logs: ./grafana/start.sh logs'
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
