#!/bin/sh

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

update_deploy_version() {
    tmp_version=/root/deploy_version
    out_version=/etc/deploy_version

    [ -s "$tmp_version" ] || return 0

    deploy_version="$(tr -d '\r\n' <"$tmp_version")"
    [ -n "$deploy_version" ] || return 1

    case "$deploy_version" in
        [0-9a-f][0-9a-f]*" "[0-9][0-9][0-9][0-9]-*) ;;
        unknown" "[0-9][0-9][0-9][0-9]-*) ;;
        *) return 1 ;;
    esac

    os_version="Linux"
    if [ -r /etc/os-release ]; then
        # shellcheck disable=SC1091
        . /etc/os-release
        os_version="${PRETTY_NAME:-Linux}"
    fi

    printf '%s %s\n' "$os_version" "$deploy_version" >"$out_version"
    rm -f "$tmp_version"
}

ensure_iperf3() {
    if ! listeners="$(ss -H -ltn 'sport = :5201')"; then
        echo "WARNING: cannot check iperf3 listener on 5201" >&2
        return 0
    fi
    [ -z "$listeners" ] || return 0

    # Measurements are optional. Preserve existing listeners and active services.
    if ! systemctl is-active --quiet iperf3.service; then
        if ! systemctl enable --now iperf3.service; then
            echo "WARNING: cannot enable/start iperf3.service" >&2
            return 0
        fi
    fi

    if ! listeners="$(ss -H -ltn 'sport = :5201')"; then
        echo "WARNING: cannot check iperf3 listener on 5201" >&2
    elif [ -z "$listeners" ]; then
        echo "WARNING: no iperf3 listener on 5201; inspect iperf3.service" >&2
    fi
}

activate() {
    if [ -f /etc/awg-server.sh ]; then
        chmod 0755 /etc/awg-server.sh
    fi

    if [ -f /etc/scripts/update-ipsets.sh ]; then
        chmod 0755 /etc/scripts/update-ipsets.sh
    fi

    chmod 0755 /etc/traffic-monitor.sh || fail "chmod traffic monitor failed"

    systemctl daemon-reload || fail "daemon-reload failed"

    networkctl reload || fail "networkd reload failed"
    systemctl enable owmb-mesh.target || fail "enable mesh target failed"
    systemctl start owmb-mesh.target || fail "mesh target start failed"
    ensure_iperf3
    update_deploy_version || fail "deploy version update failed"
    echo "OK: mesh deployed without reboot"
}

case "${1:-}" in
    activate) activate ;;
    *) fail "internal script; use deploy_servers.py" ;;
esac
