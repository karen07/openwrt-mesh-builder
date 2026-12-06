#!/bin/sh

TAG=awg-server
log_notice() { logger -t "$TAG" -p daemon.notice "$*" 2>/dev/null || :; }
log_warn() { logger -t "$TAG" -p daemon.warning "$*" 2>/dev/null || :; }
log_err() { logger -t "$TAG" -p daemon.err "$*" 2>/dev/null || :; }

ENV_FILE=/etc/awg-server.env
[ -r "$ENV_FILE" ] || exit 1
# shellcheck disable=SC1090,SC1091
. "$ENV_FILE" || exit 1

FIREWALL_DIR=/etc/openwrt-mesh
TRAFFIC_STATE=/run/mesh-traffic
INPUT_CHAIN=AWG_SERVER_INPUT
MESH_CHAIN=AWG_SERVER_MESH

SERVER_NAME="${SERVER_NAME-}"
NODE_ADDR4="${NODE_ADDR4:-}"
NODE_IFACE="${NODE_IFACE-}"
IPIP_IFACE="${IPIP_IFACE-}"
IPIP_ADDR4="${IPIP_ADDR4-}"
EXIT_SUBNETS="${EXIT_SUBNETS:-}"
IPSET_NAME="${IPSET_NAME-}"
NAT_CHAIN=AWG_SERVER_NAT
FORWARD_CHAIN=AWG_SERVER_FORWARD
ROUTE_PROBE_IP="${ROUTE_PROBE_IP-}"
AWG_SERVICES="${AWG_SERVICES:-}"

# Direct list location is owned by the shared ipsets configuration.
DIRECT_ENV_FILE=/etc/update-ipsets.env
[ -r "$DIRECT_ENV_FILE" ] || {
    log_err "missing $DIRECT_ENV_FILE"
    echo "Missing $DIRECT_ENV_FILE" >&2
    exit 1
}
# shellcheck disable=SC1090
. "$DIRECT_ENV_FILE"
IPSETS_DIR="${DIR:-/etc/ipsets}"
OUT_DIRECT="$IPSETS_DIR/${OUT_NAME:-direct.txt}"
OUT_MAIN="$IPSETS_DIR/${STATIC_NAME:-main.txt}"
MAIN_IPSET_NAME="${IPSET_NAME}_main"

die() {
    log_err "$*"
    echo "ERROR: $*" >&2
    exit 1
}

validate_runtime_config() {
    [ -n "$SERVER_NAME" ] || die "SERVER_NAME is not set in $ENV_FILE"
    [ -n "$NODE_ADDR4" ] || die "NODE_ADDR4 is not set in $ENV_FILE"
    [ -n "$NODE_IFACE" ] || die "NODE_IFACE is not set in $ENV_FILE"
    [ -n "$IPIP_IFACE" ] || die "IPIP_IFACE is not set in $ENV_FILE"
    [ -n "$IPIP_ADDR4" ] || die "IPIP_ADDR4 is not set in $ENV_FILE"
    [ -n "$IPSET_NAME" ] || die "IPSET_NAME is not set in $ENV_FILE"
    [ -n "$ROUTE_PROBE_IP" ] || die "ROUTE_PROBE_IP is not set in $ENV_FILE"
}

usage() {
    cat >&2 <<EOF_USAGE
Usage: $0 <mode>

Modes:
  network-up      apply firewall, forwarding and activate networkd links
  network-down    deactivate networkd links and remove own firewall
  guard           refresh ipsets; restore FORWARD guard if missing
EOF_USAGE
    exit 2
}

need_exit_subnets() {
    [ -n "$EXIT_SUBNETS" ] || die "EXIT_SUBNETS is not set in $ENV_FILE"
}

default_iface() {
    # shellcheck disable=SC2016
    ip -o route get "$ROUTE_PROBE_IP" \
        | awk '{for (i=1; i<=NF; i++) if ($i=="dev") {print $(i+1); exit}}'
}

wait_network() {
    # networkd configures addresses even with the links administratively down.
    for spec in "$NODE_IFACE:$NODE_ADDR4:node" "$IPIP_IFACE:$IPIP_ADDR4:ipip"; do
        iface_name="${spec%%:*}"
        rest="${spec#*:}"
        addr="${rest%:*}"
        expected="/etc/systemd/network/00-owmb-${rest##*:}.network"
        waited=0
        while [ "$waited" -lt 30 ]; do
            # shellcheck disable=SC2016
            actual=$(LC_ALL=C networkctl --no-pager status "$iface_name" 2>/dev/null \
                | awk '$1=="Network" && $2=="File:" {print $3}')
            # shellcheck disable=SC2016
            if [ "$actual" = "$expected" ] \
                && ip -o -4 addr show dev "$iface_name" 2>/dev/null \
                | awk -v addr="$addr" '$4==addr {found=1} END {exit !found}'; then
                break
            fi
            waited=$((waited + 1))
            sleep 1
        done
        [ "$waited" -lt 30 ] || die "networkd did not configure $iface_name from $expected"
    done
}

remove_nat_chain() {
    while iptables -w -t nat -C POSTROUTING -j "$NAT_CHAIN" 2>/dev/null; do
        iptables -w -t nat -D POSTROUTING -j "$NAT_CHAIN" || break
    done

    iptables -w -t nat -F "$NAT_CHAIN" 2>/dev/null || true
    iptables -w -t nat -X "$NAT_CHAIN" 2>/dev/null || true
}

install_nat_rules() {
    iface="$(default_iface)"
    apply_rules iptables iptables-restore nat nat.rules no POSTROUTING "$NAT_CHAIN" \
        || die "failed to apply NAT transaction"
    log_notice "NAT rules configured: chain=$NAT_CHAIN interface=$iface"
}

network_up() {
    log_notice "network-up started: node=$SERVER_NAME"
    need_exit_subnets
    # The module is shared; load it, never unload it during mesh shutdown.
    modprobe xt_ndpi || die "failed to load xt_ndpi"

    wait_network
    guard_apply startup
    install_nat_rules
    if [ "$(sysctl -n net.ipv4.ip_forward)" != 1 ]; then
        sysctl -p "$FIREWALL_DIR/sysctl.conf" >/dev/null \
            || die "failed to enable IPv4 forwarding"
    fi
    networkctl up "$NODE_IFACE" "$IPIP_IFACE" || die "networkd link activation failed"

    echo "OK: ${SERVER_NAME} network up"
    log_notice "network-up commands completed: node=$SERVER_NAME"
}

network_down() {
    log_notice "network-down started: node=$SERVER_NAME"
    # systemd stops Babel and AWG first. Keep the guard until both links are down.
    for link in "$IPIP_IFACE" "$NODE_IFACE"; do
        if ip link show "$link" >/dev/null 2>&1; then
            ip link set dev "$link" down || die "failed to deactivate $link"
        fi
    done
    for service in $AWG_SERVICES; do
        link="${service#awg-quick@}"
        link="${link%.service}"
        if ip link show "$link" >/dev/null 2>&1; then
            die "AWG interface $link still exists; retaining firewall"
        fi
    done
    remove_nat_chain
    remove_forward_chain
    remove_input_chains
    rm -f "$TRAFFIC_STATE/ready"
    log_notice "network-down cleanup commands completed: node=$SERVER_NAME"
    echo "OK: ${SERVER_NAME} network down"
}

# Fill temporary sets first and swap only after the complete list is loaded.
# The live sets are never flushed while iptables refers to them.
restore_ipset() {
    [ -s "$OUT_MAIN" ] || die "missing or empty main list: $OUT_MAIN"
    [ -s "$OUT_DIRECT" ] || die "missing or empty direct list: $OUT_DIRECT"

    for spec in "$MAIN_IPSET_NAME:$OUT_MAIN" "$IPSET_NAME:$OUT_DIRECT"; do
        set_name="${spec%%:*}"
        file="${spec#*:}"
        staged="${set_name}_next"
        [ "${#staged}" -le 31 ] || die "ipset name is too long: $staged"

        {
            echo "create $staged hash:net family inet hashsize 16384 maxelem 262144 -exist"
            echo "flush $staged"
            # shellcheck disable=SC2016
            awk -v set="$staged" \
                'NF && $1 !~ /^#/ { print "add " set " " $1 " -exist" }' \
                "$file"
        } | ipset restore || die "failed to load staged ipset $staged"

        ipset create "$set_name" hash:net family inet \
            hashsize 16384 maxelem 262144 -exist \
            || die "failed to create active ipset $set_name"
        ipset swap "$staged" "$set_name" \
            || die "failed to swap ipset $set_name"
        ipset destroy "$staged" \
            || die "failed to remove old staged ipset $staged"
        log_notice "ipset swapped: set=$set_name source=$file"
    done
}

# Only this project's chains are replaced. Restore commits a complete table;
# unlike flushing an attached chain this leaves the previous guard on error.
# Remove duplicate/late hooks as part of the same restore transaction.
attach_first() {
    rules=$("$1" -w -t "$2" -S "$3") || return 1
    printf '%s\n' "$rules" | awk -v p="$3" -v c="$4" \
        '$0=="-A " p " -j " c {print "-D " p " -j " c}'
    printf '%s\n' "-I $3 1 -j $4"
}

remove_chain() {
    bin=$1
    parent=$2
    child=$3
    while "$bin" -w -C "$parent" -j "$child" 2>/dev/null; do
        "$bin" -w -D "$parent" -j "$child" || break
    done
    "$bin" -w -F "$child" 2>/dev/null || :
    "$bin" -w -X "$child" 2>/dev/null || :
}

remove_forward_chain() {
    remove_chain iptables FORWARD "$FORWARD_CHAIN"
    for chain in "$MESH_CHAIN" AWG_SERVER_TX AWG_SERVER_RX AWG_SERVER_RX_LAN; do
        iptables -w -F "$chain" 2>/dev/null || :
        iptables -w -X "$chain" 2>/dev/null || :
    done
}

remove_input_chains() {
    for bin in iptables ip6tables; do
        remove_chain "$bin" INPUT "$INPUT_CHAIN"
        "$bin" -w -F AWG_SERVER_IN_MESH 2>/dev/null || :
        "$bin" -w -X AWG_SERVER_IN_MESH 2>/dev/null || :
    done
}

# Rule bodies are generated locally; only WAN, optional counters and live
# hook positions are resolved here. Never restore a complete host firewall.
apply_rules() (
    bin=$1
    restore=$2
    table=$3
    filename=$4
    accounting=$5
    shift 5
    case "$iface" in
        '' | *[!a-zA-Z0-9_.:-]*) return 1 ;;
        *) : ;;
    esac
    file=$(mktemp) || return 1
    trap 'rm -f "$file"' EXIT
    (
        awk -v wan="$iface" -v accounting="$accounting" '
            /^COMMIT$/ { next }
            /^# accounting / {
                if (accounting != "yes") next
                sub(/^# accounting /, "")
            }
            { gsub(/@WAN@/, wan); print }
        ' "$FIREWALL_DIR/$filename" || exit 1
        while [ "$#" -gt 0 ]; do
            attach_first "$bin" "$table" "$1" "$2" || exit 1
            shift 2
        done
        printf 'COMMIT\n'
    ) >"$file" && "$restore" -w --noflush <"$file"
)

apply_v4() {
    apply_rules iptables iptables-restore filter iptables.rules "$account" \
        INPUT "$INPUT_CHAIN" FORWARD "$FORWARD_CHAIN"
}

apply_v6() {
    apply_rules ip6tables ip6tables-restore filter ip6tables.rules no \
        INPUT "$INPUT_CHAIN"
}

guard_rules() {
    need_exit_subnets
    iface="$(default_iface)"
    [ -n "$iface" ] || die "failed to determine default interface"
    account=no
    if /etc/traffic-monitor.sh prepare; then account=yes; fi
    if ! apply_v4; then
        [ "$account" = yes ] || die "failed to install IPv4 firewall"
        log_warn "accounting unavailable; retrying firewall without telemetry"
        account=no
        apply_v4 || die "failed to install IPv4 firewall"
    fi
    if [ "$account" = yes ]; then
        touch "$TRAFFIC_STATE/ready" || log_warn "failed to enable traffic sampling"
    else
        rm -f "$TRAFFIC_STATE/ready"
        log_warn "traffic monitoring disabled"
    fi
    apply_v6 || die "failed to install IPv6 Babel/ICMP input rules"
    log_notice "explicit firewall installed: wan=$iface accounting=$account"
}

hook_first() {
    rules=$("$1" -w -S "$2") || return 1
    first=$(printf '%s\n' "$rules" | awk '$1=="-A" {print; exit}')
    [ "$first" = "-A $2 -j $3" ]
}

guard_apply() {
    restore_ipset
    if [ "$1" = refresh ] \
        && hook_first iptables FORWARD "$FORWARD_CHAIN" \
        && hook_first iptables INPUT "$INPUT_CHAIN" \
        && hook_first ip6tables INPUT "$INPUT_CHAIN" \
        && [ -f "$TRAFFIC_STATE/ready" ]; then
        log_notice "guard lists refreshed: FORWARD guard unchanged"
        echo "OK: refreshed main/direct ipsets; FORWARD guard unchanged"
        return 0
    fi

    guard_rules
    log_notice "guard installed: chain=$FORWARD_CHAIN main=$OUT_MAIN direct=$OUT_DIRECT"
    echo "OK: installed main/direct guard from $OUT_MAIN and $OUT_DIRECT"
}

mode="${1:-}"
validate_runtime_config
# Prevent guard timer and network-up/down from rebuilding the same chains
# or staging sets concurrently.
exec 9>/run/awg-server.lock || die 'failed to open guard lock'
flock -w 180 9 || die 'AWG guard lock timeout'
case "$mode" in
    network-up) network_up ;;
    network-down) network_down ;;
    guard) guard_apply refresh ;;
    *) usage ;;
esac
