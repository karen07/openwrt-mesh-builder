# Firewall and forwarding boundaries

## Required ownership and access

Route presence is not authorization. OpenWrt per-client policy for LAN
devices and Access users overrides global IPv4 policy through the mark, with
main/direct and strict guard as specified in [exit](exit.md).
`generate_firewall.py` creates zones only for present
interfaces: Mesh, Exit, ExitIPIP, TrustedAccess, TransitAccess; LAN/WAN
separate. `validate_firewall.py` checks those zones and rules;
`config_firewall_model.py` creates no zones and only expands `all` targets and
builds rule names. ACLs allow specific remote routers and LANs; trusted local
input differs from transit DNS-only exception. `firewall_part` is generated;
exit-route owns its dynamic rules.

Observed platform behavior (fw4, OpenWrt SNAPSHOT r39606): zone MARK rules run
in `mangle_prerouting`, zone rules and forwarding jumps run in `forward_<zone>`,
and a zone chain reached by `jump` returns to the base `forward` chain when no
rule matches, which ends in `handle_reject`. A zone pair without a
`config forwarding` entry is therefore rejected, and `allow_to_lan` rules are
restrictive rather than additive. Verified in a container on the generated
`firewall_part` for Spine01 with zone interfaces bound as devices; the
project's target release and device-level behavior are outside this
repository's evidence.

Linux operates in shared host namespace, not a separate security sandbox.
Preserve foreign rules, policies, services and files; preflight collisions
before stopping owned network. See [server-deployment](server-deployment.md).

## Generated OpenWrt rule inventory (observed)

Beyond zones and ACL rules, `generate_firewall.py` emits, for present zones
only: overlay input `Allow-Babel-<zone>` UDP 6696 and `Allow-Iperf-<zone>`
TCP/UDP 5201 for Mesh and Exit; WAN listeners `Allow-Mesh-<target>` for each
mesh link and `Allow-Exit-Reverse-<hub>` for each EXIT reverse listener on
routers that are mesh hubs, plus `Allow-<group>` for every Access group (TCP
for OpenVPN, else UDP); the forwarding matrix LAN to ExitIPIP/Exit/Mesh, Mesh
to Exit, Exit to Mesh, TrustedAccess to LAN/Mesh/Exit/ExitIPIP/WAN and
TransitAccess to Mesh/Exit/ExitIPIP/WAN; and IPv4 `dest_net` ipsets `main` and
`direct` with timeout 0 and counters 0. `main` loads `/etc/ipsets/main.txt` via
`loadfile`; `direct` is declared empty and a `config include` of type `nftables`
at `ruleset-append` loads `/etc/ipsets/direct.nft`, so fw4 does not parse the
large direct list line by line. Emitted order is global mark and drop rules,
then LAN and Access client rules, then the final main MARK. Access client rules
use the `TrustedAccess` or `TransitAccess` source zone rather than `lan`.

## Linux generated predicates

`generate_server_runtime.py#build_server_firewall` emits owned rule fragments
in etc/openwrt-mesh/{iptables,ip6tables,nat}.rules, not full host firewall.
INPUT allows exact generated WAN UDP ListenPort values (not a port range).
Owned overlay input permits Babel UDP 6696 IPv4/IPv6, IPv4 IPIP to receiver,
SSH TCP 22, iperf3 TCP/UDP 5201 and ICMP/ICMPv6. Public SSH, unrelated WAN
ICMP/established traffic, loopback and replies to reverse AWG without fixed
port remain host responsibilities. No equivalent IPv6 forwarding/NAT change.

| Ingress / egress | Predicate | Action |
| --- | --- | --- |
| IPIP / WAN | client source | TX: main/direct DROP, nDPI TCP/UDP DROP, optional account, ACCEPT |
| WAN / IPIP or owned AWG | ESTABLISHED,RELATED, client destination | RX: nDPI observation, optional account, ACCEPT |
| IPIP / WAN | remaining source | DROP |
| owned AWG / WAN | any | DROP |
| owned AWG / owned AWG | any | mesh ACCEPT |
| unmatched | - | return to host rules |

Guard precedes TX accounting and ACCEPT, including established client traffic.
No generic TCP 80/443 or UDP 443 bypass. Inbound nDPI --all is nonterminal
observation, not a symmetric download drop. xt_ndpi classification cannot
promise detection of all encrypted BitTorrent or selective seeding block.

`config_exit_model.py#server_client_networks` / #server_exit_subnets provide
exact LAN+Access union; adjacent prefixes may collapse without widening.
NAT matches original conntrack direction, source in union and WAN egress;
SNAT if exit_ip configured, else MASQUERADE. POSTROUTING lacks ingress
interface selector; disjoint client networks are an invariant. /16 bitmap
accounting storage is not a permission rule. See [monitoring](monitoring.md).

## Application, list refresh and failure (observed)

`awg-server.sh#apply_rules` substitutes validated @WAN@, conditionally includes
accounting lines, builds temporary restore files, removes duplicate exact hooks
and inserts owned jumps at position 1, commits --noflush. AWG_SERVER_INPUT,
AWG_SERVER_FORWARD, AWG_SERVER_MESH, AWG_SERVER_NAT, AWG_SERVER_IN_MESH,
AWG_SERVER_TX, AWG_SERVER_RX and AWG_SERVER_RX_LAN factor predicates. Early
owned ACCEPT can precede later foreign policy; no guarantee against future
Docker/VPN changes. Existing packet/conntrack marks are not reserved. IPv4,
IPv6, NAT and set operations are separate, not transactional rollback.

`update-ipsets.sh` shared by OpenWrt and Linux: main.txt permanent exclusions;
direct.txt dynamic country/ASN address ranges with CIDR-squash (-r). Static IP
exceptions from EXIT_DIRECT_STATIC_IPSETS belong to main.txt, not direct.txt. Router UCI
and server env consume same generated policy. `awg-server.sh#restore_ipset`
requires both nonempty files, stages \_next sets, swaps, destroys old; main
and direct swap separately. Normal refresh does not rebuild FORWARD.
exit-direct-guard.service ignores update failure before running guard. It is a
oneshot with TimeoutStartSec=300, PartOf/Requisite/After owmb-mesh.target and
RELOAD_FIREWALL=0, so the server path never reloads an OpenWrt firewall.
exit-direct-guard.timer runs it daily at 04:00 Europe/Moscow with
Persistent=true, is PartOf=owmb-mesh.target and is enabled for timers.target.
`network_up`, `network_down`, `guard_apply` serialize with /run/awg-server.lock
(180 s exclusive timeout). Shutdown deactivates IPIP/node and refuses guard
removal if AWG remains.

`guard_apply refresh` fast path checks first IPv4 FORWARD/INPUT and IPv6 INPUT
hooks and monitoring ready after list swaps. Does not compare rule bodies,
NAT hooks or current WAN with installed templates. Foreign in-chain edit/WAN
change can escape detection; inspect rules and managed restart
(systemctl restart owmb-mesh.target), never clear global host chains. Accounting
prepare failure permits filter without accounting; no ready means no sampling.

`awg-server.sh` exits 1 when `/etc/awg-server.env` is unreadable or cannot be
sourced, and exits 1 with a log entry when `/etc/update-ipsets.env` is missing.
`validate_runtime_config` requires `SERVER_NAME`, `NODE_ADDR4`, `NODE_IFACE`,
`IPIP_IFACE`, `IPIP_ADDR4`, `IPSET_NAME` and `ROUTE_PROBE_IP`; the main set is
`${IPSET_NAME}_main`; `network-up` and `guard` require `EXIT_SUBNETS`;
`network-up` aborts when `modprobe xt_ndpi` fails; the WAN interface is derived
from `ip -o route get $ROUTE_PROBE_IP`; an unknown mode prints usage and
exits 2. Every mode takes `/run/awg-server.lock` with a 180 s timeout.

## List production and error boundary

`generate_runtime.py#direct_static_lines` combines LOCAL_DIRECT_IPSETS,
configured static IP exceptions, public spine listen IPs and EXIT listen/
egress IPs, stripping blank/comment lines and de-duplicating in input order.
`build_direct_ipset_lines` stages main in a temporary directory, invokes
update-ipsets with ENV_FILE=/dev/null, RELOAD_FIREWALL=0 and NFT_NAME set,
checks main unchanged and reads nonempty direct plus the router nft file.
Linux restore requires nonempty direct; do not copy main into direct to make a
check pass.

`update-ipsets.sh`: use explicit ENV_FILE, otherwise Linux env when no UCI
config, otherwise OpenWrt UCI. COUNTRIES and ASNS must be configured (possibly
empty); overcoverage value must be nonempty. Fetch the country CSV gzip once,
verify gzip and select IPv4 lines matching configured country codes. Each ASN
gets a separate aggregated IPv4 download. Empty/malformed source selection,
failed curl or optimizer leaves the old direct file intact before replacement.
Both dynamic sources empty is an error. cidr-squash -q -r -p overcoverage is
applied only to the staged direct list, so direct.txt carries IPv4 ranges. When
`NFT_NAME` is set (OpenWrt UCI `nft_name`, default `direct.nft`), update-ipsets
wraps the same range lines in a raw `add element inet fw4 direct { ... }`
include; both files have identical coverage. The Linux server env does not set
`NFT_NAME`, so server runs do not create the nft file. The Linux
`ipset hash:net family inet` restore accepts IPv4 ranges and expands them
internally to networks; with zero overcoverage that expansion is the exact CIDR
decomposition. Exact byte equality of both direct.txt and direct.nft skips
replace/reload; each changed file is renamed before firewall reload, then
restart if reload fails. The router include is applied only by a full fw4
reload, not by reload-sets. A failure after direct.txt replacement but before
direct.nft replacement can leave the two outputs divergent until the next
successful run; reload is attempted only after both replacements. The top-level
`reload_firewall_if_needed "$changed" || :` swallows double reload/restart
failure, and the next unchanged refresh may not retry. Check logs and live sets,
not just script exit status. Staging filenames for direct and nft are fixed
relative to output; no independent lock in this script. Concurrent manual
invocations can interfere. Do not confuse list replacement with the server's
separately locked ipset swap and guard activation.

`update-ipsets.sh` defaults to `DIR=/etc/ipsets`, `STATIC_NAME=main.txt`,
`OUT_NAME=direct.txt`, `CONNECT_TIMEOUT=10`, `MAX_TIME=180`, `RETRY=3` and
`RELOAD_FIREWALL=1`; OpenWrt UCI `nft_name` defaults to `direct.nft` and the
server environment leaves `NFT_NAME` unset. The implementation default for
direct overcoverage is 0. It aborts when the main list is missing or empty,
rejects country codes that are not two letters, and skips the firewall reload
with a warning when `/etc/init.d/firewall` is not executable.

## Restore, shutdown and validation correspondence (observed)

`awg-server.sh#apply_rules` executes in a subshell, validates WAN interface
characters, uses mktemp with EXIT cleanup, substitutes @WAN@ and removes
accounting lines unless enabled. It removes exact duplicate parent jumps and
inserts one at position 1 in the same --noflush restore input, preserving the
old table if that restore fails. Only one table is committed at a time.
`guard_rules` retries failed IPv4 restore without accounting if prepare had
succeeded; if retry fails, abort. Ready is published only after IPv4 success;
failed touch is a warning. IPv6 is applied afterward: its failure does not
undo IPv4 or ready. NAT follows guard on network-up; sysctl and networkctl up
follow NAT. wait_network allows 30 one-second polls per link for exact
00-owmb network file and IPv4 address. A later failure can leave earlier
state applied; no rollback across these stages.
`restore_ipset` checks both lists nonempty before either swap, builds hash:net
family inet with hashsize 16384/maxelem 262144, flushes only staging set,
then restores, creates active if necessary, swaps and destroys old staged
set. Any failing command aborts; failed cleanup after swap leaves new active
state, and first successful swap is not undone by a second-list failure.
Staging names must fit 31 characters. Retry flushes the staging set again.
`network_down` first deactivates IPIP/node and checks absence of every owned
AWG interface. NAT/filter removal loops only exact jumps; flush/delete errors
are suppressed. Therefore network-down success alone does not establish full
cleanup. Deployment separately checks chain absence before replacing resources.

`validate_firewall.py#validate_firewall` checks present/absent zones, exact
network membership and policies, named mark rules (including initial enable
and !direct behavior), DNS exception, WAN listen protocols/ports and expanded
ACL source subnet/destination. It also compares canonical parsed ordered
sections with build_firewall_blocks (sort options/list values within each
section); no template marker or additional sections. This validates generator
correspondence rather than an independent packet-policy oracle.
`validate_runtime_files.py#validate_ipset_files` requires `direct.nft` in each
router ipset directory and checks that its element intervals equal direct.txt;
server directories retain only main.txt and direct.txt.
`validate_runtime_files.py#validate_server_env` byte-compares rebuilt Linux
firewall/network files and checks exact env key/value sets. Actual iptables
backend, hook placement, injected host rules and packet acceptance require
live checks; see [server-deployment](server-deployment.md).

## Acceptance

Check generated exact subnet union and actual netfilter hook order, LAN and
Access TX/RX, reverse NAT, main/direct guard, nDPI observation/drop, AWG transit,
unknown source, strict router reload, accounting failure, and shared Docker/VPN
host isolation. Static construction is not runtime verification. Live restore
error paths, external firewall reload and nDPI effectiveness remain open.
