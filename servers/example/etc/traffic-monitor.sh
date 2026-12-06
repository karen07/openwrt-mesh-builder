#!/bin/sh
# Counters are read, never reset, by the sampling timer.
set -eu
# Runtime environment is generated per EXIT and is not a source-tree file.
# shellcheck disable=SC1090,SC1091
. /etc/awg-server.env
STATE=/run/mesh-traffic
HISTORY=/var/lib/mesh-traffic
umask 077

prepare() {
    mkdir -p "$STATE"
    # Invalidate the sampling baseline before a partial change.
    [ -f "$STATE/ready" ] || cat /proc/sys/kernel/random/uuid >"$STATE/epoch"
    rm -f "$STATE/ready"
    [ -n "${TRAFFIC_RANGES:-}" ] || return 1
    for range in ${TRAFFIC_RANGES:-}; do
        a=${range%%.*}
        rest=${range#*.}
        b=${rest%%.*}
        for dir in tx rx; do
            name=mesh_${dir}_${a}_${b}
            names=$(ipset list -n) || return 1
            if ! printf '%s\n' "$names" | grep -Fxq "$name"; then
                cat /proc/sys/kernel/random/uuid >"$STATE/epoch"
                # Publish only a fully populated set. Never re-add live entries:
                # ipset -exist add may reset their counters.
                staged=${name}_new
                ipset destroy "$staged" 2>/dev/null || :
                ipset create "$staged" bitmap:ip range "$range" counters || return 1
                if ! ipset add "$staged" "$range" \
                    || ! ipset rename "$staged" "$name"; then
                    ipset destroy "$staged" || :
                    return 1
                fi
            fi
        done
    done
    [ -s "$STATE/epoch" ] || cat /proc/sys/kernel/random/uuid >"$STATE/epoch"
    # Range change also invalidates the baseline even when sets already exist.
    if [ "$(cat "$STATE/ranges" 2>/dev/null || :)" != "${TRAFFIC_RANGES:-}" ]; then
        cat /proc/sys/kernel/random/uuid >"$STATE/epoch"
        printf '%s\n' "${TRAFFIC_RANGES:-}" >"$STATE/ranges"
    fi
}

sample() {
    mkdir -p "$HISTORY"
    find "$HISTORY" -maxdepth 1 -type f -name '*.tsv.gz' -mmin +10080 -delete
    # Do not contend with guard changes or a deploy.
    exec 9>/run/awg-server.lock
    flock -s -w 2 9 || exit 0
    [ -f "$STATE/ready" ] || exit 0
    stamp=$(date +%s)
    boot=$(cat /proc/sys/kernel/random/boot_id)
    epoch=$(cat "$STATE/epoch")
    tmp=$(mktemp -d "$HISTORY/.sample.XXXXXX")
    trap 'rm -rf "$tmp"' EXIT
    printf 'S\t%s\t%s\t%s\n' "$stamp" "$boot" "$epoch" >"$tmp/sample"
    for range in ${TRAFFIC_RANGES:-}; do
        a=${range%%.*}
        rest=${range#*.}
        b=${rest%%.*}
        for dir in tx rx; do
            ipset save "mesh_${dir}_${a}_${b}" >"$tmp/set"
            # ipset save: add SET IP packets N bytes N
            awk -v d="$dir" '
                $1=="add" && $4=="packets" && $6=="bytes" && ($5+0 || $7+0) {
                    printf "T\t%s\t%s\t%s\t%s\n", $3,d,$7,$5
                }
            ' "$tmp/set" >>"$tmp/sample"
        done
    done
    awk '
        /^cpu / {
            printf "M\tcpu_total_ticks\t%.0f\n", $2+$3+$4+$5+$6+$7+$8+$9
            printf "M\tcpu_idle_ticks\t%.0f\n", $5+$6
            printf "M\tcpu_softirq_ticks\t%s\n", $8
        }
    ' /proc/stat >>"$tmp/sample"
    awk '
        /^MemTotal:/ {printf "M\tram_total_bytes\t%.0f\n",$2*1024}
        /^MemAvailable:/ {printf "M\tram_available_bytes\t%.0f\n",$2*1024}
    ' /proc/meminfo >>"$tmp/sample"
    for field in count max; do
        path=/proc/sys/net/netfilter/nf_conntrack_$field
        [ ! -r "$path" ] \
            || printf 'M\tconntrack_%s\t%s\n' "$field" "$(cat "$path")" >>"$tmp/sample"
    done
    # ROUTE_PROBE_IP is supplied by the generated environment above.
    ROUTE_PROBE_IP=${ROUTE_PROBE_IP:?}
    wan=$(ip -o route get "$ROUTE_PROBE_IP" | awk '
        {for(i=1;i<NF;i++) if($i=="dev") {print $(i+1);exit}}
    ')
    for field in \
        rx_bytes tx_bytes rx_packets tx_packets \
        rx_dropped tx_dropped rx_errors tx_errors; do
        path=/sys/class/net/$wan/statistics/$field
        [ ! -r "$path" ] || printf 'M\twan_%s\t%s\n' "$field" "$(cat "$path")" >>"$tmp/sample"
    done
    printf 'M\tuptime_seconds\t%s\n' "$(awk '{printf "%d",$1}' /proc/uptime)" >>"$tmp/sample"
    printf 'E\n' >>"$tmp/sample"
    gzip -c "$tmp/sample" >"$tmp/sample.gz"
    mv "$tmp/sample.gz" "$HISTORY/$stamp.tsv.gz"
}

history() {
    since=${1:-0}
    case "$since" in
        '' | *[!0-9]*) exit 2 ;;
        *) : ;;
    esac
    for file in "$HISTORY"/*.tsv.gz; do
        [ -f "$file" ] || continue
        stamp=${file##*/}
        stamp=${stamp%%.*}
        if [ "$stamp" -gt "$since" ]; then
            # A concurrent retention cleanup can remove an old file; fail and retry.
            gzip -dc "$file"
        fi
    done
}

case "${1:-}" in
    prepare) prepare ;;
    sample) sample ;;
    history) history "${2:-0}" ;;
    *) exit 2 ;;
esac
