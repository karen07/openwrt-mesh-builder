# Firewall, direct lists and Linux forwarding

Required: route knowledge is not access permission; per-device IPv4 policy
has priority over global policy. Preserve host rules and unrelated services.

OpenWrt: `generate_firewall.py`, `config_firewall_model.py`, `validate_firewall.py`
create zones only for present interfaces: Mesh, Exit, ExitIPIP, TrustedAccess,
TransitAccess; base LAN/WAN are separate. `allow_to_router` and `allow_to_lan`
authorize specific targets; trusted input is distinct from transit DNS-only
exceptions. `firewall_part` is regenerated; runtime `exit-route.sh` owns only
its dynamic rules. See [exit](exit.md) for mode semantics and WAN guards.

Linux: `generate_server_runtime.py#build_server_firewall` emits
`etc/openwrt-mesh/{iptables,ip6tables,nat}.rules`; not standalone full firewall
files. `awg-server.sh#apply_rules` substitutes `@WAN@`, includes accounting
lines only when sets are ready, and applies owned chains/hooks with noflush
restore. Managed `AWG_SERVER_INPUT`, `AWG_SERVER_FORWARD`, `AWG_SERVER_MESH`,
`AWG_SERVER_NAT`, `AWG_SERVER_IN_MESH`, `AWG_SERVER_TX`, `AWG_SERVER_RX`,
`AWG_SERVER_RX_LAN` factor predicates. Preflight requires templates and checks
names before stopping the old service. Hooks at head of host chains can ACCEPT
matching mesh packets before later foreign restrictions; global policies and
foreign rules are not reset. This is a shared host netns, not namespace isolation.

Allow AWG UDP ListenPort on WAN; Babel UDP 6696 IPv4/IPv6, IPv4 IPIP to local
receiver, SSH TCP 22, iperf3 TCP/UDP 5201, ICMP/ICMPv6 on owned overlay
interfaces. Public SSH, unrelated WAN ICMP/established, loopback and replies
to reverse AWG UDP without fixed port remain host firewall responsibilities.
Do not change IPv6 forwarding/NAT. Forward owned AWG-to-AWG transit and
IPIP-to-WAN from exact configured LAN and Access /24 prefixes, plus
established/related WAN replies to owned interfaces. IPIP ingress to WAN
with unknown source and AWG-to-WAN without IPIP are blocked. Guard precedes
accounting/ACCEPT including established client traffic; independently DROP
both main and direct destinations on EXIT, and detected BitTorrent TCP/UDP
via xt_ndpi. No generic 80/443 exclusion. Classification is not a guarantee
of detecting all encrypted traffic or selectively blocking seeding.

`EXIT_SUBNETS` from `tools/config_exit_model.py#server_exit_subnets` is the
exact LAN+Access union (adjacent prefixes may be collapsed without widening),
not all RFC1918. NAT original conntrack direction,
source in that union and WAN egress; SNAT to configured exit_ip or MASQUERADE.
POSTROUTING has no ingress-interface selector here, so disjoint source
networks are an invariant. Preflight observes current routes, cannot protect
against future Docker/VPN changes. Existing packet/conntrack marks are not
reserved. Hook order can change with foreign firewall reload; guard refresh
restores missing/displaced owned hooks. Configuration changes require
`systemctl restart owmb-mesh.target`.

Direct lists: `routers/example/files/etc/scripts/update-ipsets.sh` is shared
by both platforms. `main.txt` is permanent exclusions; `direct.txt` comes
from configured country/ASN sources, CIDR optimization and static inputs.
Router UCI vs server env are separate consumers of the same model. Linux
`restore_ipset` stages then swaps sets, without rebuilding live FORWARD on a
normal list refresh. `exit-direct-guard.service` ignores a list refresh error
for purposes of executing guard afterward; timer refreshes independently.
Guard must precede accounting. Accounting failure must not stop forwarding;
see [monitoring](monitoring.md). Source anchors: `awg-server.sh#network_up`,
`#guard_apply`, `#restore_ipset`, `#install_nat_rules`, `#apply_rules`.

Acceptance: inspect actual restore and hook ordering with Docker/other VPNs;
verify direct/main and BitTorrent guard, transit, Access and LAN, reverse NAT,
no unrelated chains changed, and strict policy during OpenWrt reload. Static
checks do not prove netfilter runtime behavior or nDPI effectiveness.

## Linux rule construction and refresh boundaries (observed)

`generate_server_runtime.py#build_server_firewall` reads actual generated AWG
ListenPort values, not an unrestricted port range. INPUT dispatches only exact
owned AWG interface names to the mesh input subchain. IPv4 forward predicates:

| Ingress / egress | Further condition | Action |
| --- | --- | --- |
| IPIP / WAN | client source | TX: main/direct DROP, nDPI TCP/UDP DROP, optional accounting, ACCEPT |
| WAN / IPIP or owned AWG | ESTABLISHED,RELATED and client destination | RX: nDPI observation, optional accounting, ACCEPT |
| IPIP / WAN | remaining source | DROP |
| owned AWG / WAN | any | DROP |
| owned AWG / owned AWG | any | mesh ACCEPT |
| other | none matched | return to host rules |

NAT is separate original-direction source+WAN matching; client network union
is exact even when adjacent /24s collapse. /16 accounting range is only set
storage, not an access permit. The inbound nDPI `--all` rule has no terminal
jump; do not describe it as a symmetric download block.

`awg-server.sh` serializes network-up/down and guard with `/run/awg-server.lock`
(180 s exclusive timeout). `restore_ipset` requires both files nonempty, builds
`_next`, swaps, destroys old; main/direct swaps are separate. `apply_rules`
constructs a temporary restore file, substitutes validated WAN name, includes
commented accounting rules only on success, removes duplicate exact hooks
and inserts at position 1, commits with `--noflush`. IPv4 filter, IPv6 filter,
NAT and set updates are separate operations. A v6 failure after v4 success is
not a rollback. Shutdown deactivates IPIP/node and refuses to remove guard
if an AWG interface remains.

`guard_apply refresh` fast path checks the first IPv4 FORWARD/INPUT and IPv6
INPUT hooks and monitoring `ready`, after list swaps. It does NOT compare
rule bodies, NAT hooks or current WAN against installed rule templates. A
foreign in-chain edit or WAN change can remain undetected; inspect actual
rules and use managed restart for repair. If accounting preparation fails,
IPv4 filter can be installed without accounting; no ready marker means sampling
skips. Do not repair by clearing host chains. This is an explicit limitation,
not approval of arbitrary third-party mutation.
