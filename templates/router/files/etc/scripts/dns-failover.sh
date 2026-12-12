#!/bin/sh

# shellcheck disable=SC1091
. /lib/functions.sh
TAG='dns-failover'
log_notice() { logger -t "$TAG" -p daemon.notice "$*" 2>/dev/null || :; }
log_warn() { logger -t "$TAG" -p daemon.warning "$*" 2>/dev/null || :; }
log_err() { logger -t "$TAG" -p daemon.err "$*" 2>/dev/null || :; }
log_debug() { [ "${LOG_DEBUG:-0}" = 1 ] && logger -t "$TAG" -p daemon.debug "$*" || :; }
config_load dns_failover
DOMAIN=''
INTERVAL='5'
RESOLV='/tmp/resolv.conf.d/resolv.conf.auto'
RESOLV_WAIT_MAX='300'
config_get DOMAIN main domain
config_get INTERVAL main interval 5
config_get RESOLV main resolv /tmp/resolv.conf.d/resolv.conf.auto
config_get RESOLV_WAIT_MAX main resolv_wait_max 300
PROVIDER_DOMAINS=''
add_provider_domain() { PROVIDER_DOMAINS="${PROVIDER_DOMAINS:+$PROVIDER_DOMAINS }$1"; }
config_list_foreach main provider_domain add_provider_domain
[ -n "$DOMAIN" ] || {
    log_err 'missing DNS probe domain'
    echo 'dns_failover: missing domain' >&2
    exit 1
}

get_doh_endpoints_from_uci() {
    i=0
    eps_doh=""

    while uci -q get "https-dns-proxy.@https-dns-proxy[$i]" >/dev/null 2>&1; do
        p="$(uci -q get "https-dns-proxy.@https-dns-proxy[$i].listen_port" 2>/dev/null)"
        if [ -n "$p" ]; then
            if [ -z "$eps_doh" ]; then
                eps_doh="127.0.0.1:${p}"
            else
                eps_doh="$eps_doh 127.0.0.1:${p}"
            fi
        fi
        i=$((i + 1))
    done

    echo "$eps_doh"
}

resolv_has_nameservers() {
    [ -f "$RESOLV" ] || return 1
    grep -qE '^[[:space:]]*nameserver[[:space:]]+' "$RESOLV" 2>/dev/null
}

wait_for_resolv_nameservers() {
    waited=0

    while [ "$waited" -lt "$RESOLV_WAIT_MAX" ]; do
        if resolv_has_nameservers; then
            return 0
        fi

        sleep 1
        waited=$((waited + 1))
    done

    return 1
}

get_nameservers_from_resolv() {
    eps_resolv=""
    resolv_dns="$(
        sed -n \
            's/^[[:space:]]*nameserver[[:space:]]\{1,\}\([^[:space:]#][^[:space:]#]*\).*$/\1/p' \
            "$RESOLV" 2>/dev/null | xargs echo
    )"

    for dns in $resolv_dns; do
        if [ -n "$dns" ]; then
            if [ -z "$eps_resolv" ]; then
                eps_resolv="${dns}:53"
            else
                eps_resolv="$eps_resolv ${dns}:53"
            fi
        fi
    done

    echo "$eps_resolv"
}

build_endpoints() {
    eps_doh="$(get_doh_endpoints_from_uci)"
    eps_resolv="$(get_nameservers_from_resolv)"

    if [ -n "$eps_doh" ] && [ -n "$eps_resolv" ]; then
        echo "$eps_doh $eps_resolv"
    elif [ -n "$eps_doh" ]; then
        echo "$eps_doh"
    else
        echo "$eps_resolv"
    fi
}

nslookup_ok() {
    _ep="$1"
    nslookup "$DOMAIN" "$_ep" >/dev/null 2>&1
}

best_available_endpoint() {
    for _ep in "$@"; do
        if nslookup_ok "$_ep"; then
            echo "$_ep"
            return 0
        fi
    done

    return 1
}

last_endpoint() {
    _last=""

    for _ep in "$@"; do
        _last="$_ep"
    done

    [ -n "$_last" ] || return 1
    echo "$_last"
}

dnsmasq_server_value() {
    _ep="$1"
    _ip="${_ep%:*}"
    _port="${_ep##*:}"
    echo "${_ip}#${_port}"
}

endpoint_from_dnsmasq_server_value() {
    _value="$1"

    case "$_value" in
        /*)
            return 1
            ;;
        *'#'*)
            _ip="${_value%#*}"
            _port="${_value##*#}"
            echo "${_ip}:${_port}"
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

current_endpoint() {
    for _server in $(uci -q get dhcp.@dnsmasq[0].server 2>/dev/null); do
        _ep="$(endpoint_from_dnsmasq_server_value "$_server" || true)"
        if [ -n "$_ep" ]; then
            echo "$_ep"
            return 0
        fi
    done

    return 1
}

dnsmasq_domain_server_value() {
    _domain_server_domain="$1"
    _domain_server_ep="$2"
    _domain_server_upstream="$(dnsmasq_server_value "$_domain_server_ep")"
    echo "/${_domain_server_domain}/${_domain_server_upstream}"
}

dnsmasq_server_value_configured() {
    _expected="$1"

    for _configured in $(uci -q get dhcp.@dnsmasq[0].server 2>/dev/null); do
        [ "$_configured" = "$_expected" ] && return 0
    done

    return 1
}

dnsmasq_provider_domains_configured() {
    _provider_eps_resolv="$(get_nameservers_from_resolv)"

    for _provider_domain in $PROVIDER_DOMAINS; do
        for _provider_ep_resolv in $_provider_eps_resolv; do
            _provider_val="$(
                dnsmasq_domain_server_value "$_provider_domain" "$_provider_ep_resolv"
            )"
            dnsmasq_server_value_configured "$_provider_val" || return 1
        done
    done

    return 0
}

add_dnsmasq_provider_domain_servers() {
    _provider_eps_resolv="$(get_nameservers_from_resolv)"

    for _provider_domain in $PROVIDER_DOMAINS; do
        for _provider_ep_resolv in $_provider_eps_resolv; do
            _provider_val="$(
                dnsmasq_domain_server_value "$_provider_domain" "$_provider_ep_resolv"
            )"
            uci -q add_list "dhcp.@dnsmasq[0].server=${_provider_val}" || return 1
        done
    done

    return 0
}

set_dnsmasq_server_endpoint() {
    _set_ep="$1"
    _set_val="$(dnsmasq_server_value "$_set_ep")"

    uci -q del dhcp.@dnsmasq[0].server >/dev/null 2>&1
    add_dnsmasq_provider_domain_servers || {
        log_err "failed to configure provider-domain DNS forwards"
        return 1
    }
    uci -q add_list "dhcp.@dnsmasq[0].server=${_set_val}" || {
        log_err "failed to configure dnsmasq upstream=$_set_ep"
        return 1
    }
    uci -q commit dhcp || {
        log_err "failed to commit dnsmasq UCI configuration"
        return 1
    }
    # A failed restart must not be reported as a successful switch.
    /etc/init.d/dnsmasq restart >/dev/null 2>&1 || {
        log_err "dnsmasq restart failed after upstream=$_set_ep"
        return 1
    }
    return 0
}

apply_once() {
    endpoints="$(build_endpoints)"
    cur=''
    target=''
    if [ -z "$endpoints" ]; then
        log_warn "no DNS endpoints: no https-dns-proxy listen_port or nameserver in $RESOLV"
        return 0
    fi
    cur="$(current_endpoint || true)"
    # shellcheck disable=SC2086
    target="$(best_available_endpoint $endpoints || true)"
    if [ -z "$target" ]; then
        # shellcheck disable=SC2086
        target="$(last_endpoint $endpoints || true)"
        log_warn "no working DNS endpoint; fallback=${target:-none} endpoints=[$endpoints]"
    fi
    [ -n "$target" ] || return 0

    if [ "$cur" = "$target" ]; then
        if dnsmasq_provider_domains_configured; then
            log_debug "DNS configuration unchanged: upstream=$target"
            return 0
        fi
        set_dnsmasq_server_endpoint "$target" || return 1
        log_notice "dnsmasq provider-domain forwards applied: upstream=$target" \
            "(restart returned success)"
    else
        set_dnsmasq_server_endpoint "$target" || return 1
        log_notice "dnsmasq upstream configuration switched: previous=${cur:-none}" \
            "current=$target (restart returned success)"
    fi
    return 0
}

# Recovery runs after upstream selection; procd owns process lifetime.
doh_probe() {
    # shellcheck disable=SC3043
    local response
    response="$(nslookup -type=A -timeout=3 -retry=1 "$DOMAIN" "$1" 2>/dev/null)" || return 1
    printf '%s\n' "$response" | awk '
        /^Name:/ { answer=1 }
        answer && /^Address:/ { found=1 }
        END { exit !found }
    '
}

doh_restart_instance() {
    # shellcheck disable=SC3043
    local snapshot request
    snapshot="$(ubus -t 3 call service list '{"name":"https-dns-proxy"}')" || return 1
    request="$(printf '%s\n' "$snapshot" | jq -ce --arg port "${1##*:}" '
        [(."https-dns-proxy".instances // {}) | to_entries[]
         | select(.value.command[0] == "/usr/sbin/https-dns-proxy")
         | select(.value.command as $c | ($c | index("-p")) as $i
                  | $i != null and ($c[$i+1] | tostring) == $port)]
        | select(length == 1) | .[0]
        | select(.key != "" and .value.running == true and .value.respawn.retry == 0)
        | {name:"https-dns-proxy", instance:.key, signal:9}' 2>/dev/null)" || return 1
    ubus -t 3 call service signal "$request" >/dev/null
}

monotonic_seconds() {
    cut -d. -f1 /proc/uptime
}

recovery_tick() {
    # shellcheck disable=SC3043
    local ep failed='' twice='' eligible='' candidate=''
    for ep in $(get_doh_endpoints_from_uci); do
        doh_probe "$ep" && continue
        failed="$failed $ep"
        case " $failed_once " in
            *" $ep "*) twice="$twice $ep" ;;
            *) continue ;;
        esac
        case " $failed_twice " in
            *" $ep "*) eligible="$eligible $ep" ;;
            *) : ;;
        esac
    done
    failed_once="$failed"
    failed_twice="$twice"
    [ -n "$failed" ] || tried=''
    [ "$(monotonic_seconds)" -ge "$next_restart" ] || return 0
    [ -n "$eligible" ] || return 0
    # Try each eligible endpoint once before retrying the first one.
    for ep in $eligible; do
        case " $tried " in
            *" $ep "*) continue ;;
            *) : ;;
        esac
        candidate="$ep"
        break
    done
    if [ -z "$candidate" ]; then
        tried=''
        for candidate in $eligible; do break; done
    fi
    if doh_probe "$candidate"; then
        # A recovered candidate breaks the failure streak; start a fresh window.
        failed_once=''
        failed_twice=''
        return 0
    fi
    tried="$tried $candidate"
    next_restart=$(($(monotonic_seconds) + 300))
    if doh_restart_instance "$candidate"; then
        log_warn "DoH recovery: requested respawn of $candidate"
    else
        log_debug "DoH recovery: $candidate not signalled (procd state or ubus error)"
    fi
}

case "${1:-run}" in
    once)
        apply_once
        ;;

    run)
        if ! wait_for_resolv_nameservers; then
            log_err "no nameserver entries in $RESOLV within ${RESOLV_WAIT_MAX}s"
            echo "ERROR: no nameserver entries appeared in $RESOLV within ${RESOLV_WAIT_MAX}s"
            exit 1
        fi

        log_notice "started: domain=$DOMAIN interval=${INTERVAL}s resolv=$RESOLV" \
            "provider_domains=[$PROVIDER_DOMAINS]"
        trap 'log_notice "service stopped"; exit 0' TERM INT
        failed_once=''
        failed_twice=''
        tried=''
        next_restart=0
        next_recovery=0
        while true; do
            apply_once || log_debug "DNS apply attempt failed"
            if [ "$(monotonic_seconds)" -ge "$next_recovery" ]; then
                recovery_tick
                next_recovery=$(($(monotonic_seconds) + 60))
            fi
            sleep "$INTERVAL"
        done
        ;;

    *)
        echo "Usage: $0 [run|once]" >&2
        exit 2
        ;;
esac
