# IPv4 egress policy

## Required behavior

Select egress independently of the transport route. `main` (ordinary Linux
routing, including internal routes) takes priority over `direct`, even on
intersection. `direct.txt` is refreshed dynamically. Modes for other IPv4:

| Mode | main | direct | Reachable | Unreachable |
| --- | --- | --- | --- | --- |
| DIRECT | main | WAN | WAN | WAN |
| AUTO | main | WAN | first reachable EXIT | next EXIT or WAN |
| SPLIT_FAIL_OPEN | main | WAN | fixed EXIT | WAN |
| SPLIT_FAIL_CLOSED | main | WAN | fixed EXIT | DROP |
| EXIT_FAIL_OPEN | main | DROP | fixed EXIT | WAN |
| EXIT_FAIL_CLOSED | main | DROP | fixed EXIT | DROP |

Strict modes must block WAN fallback for protected destinations. Per-client
rules override global policy through the mark, not through section order: the
generated file emits the global mark and drop rules, then the LAN and Access
client rules, then the final main MARK, and fw4 evaluates zone MARK rules in
`mangle_prerouting` before the forward-chain drops that require the global
policy mark. Equivalent IPv6 EXIT policy is not implemented.

## Configuration and generated representation

`config_exit_model.py#load_exit_policy` and `config_schema.py` define the
root `exit_route` (mode, exit, auto_exit). Omission defaults to AUTO, ordered
by EXIT names. A specified root auto_exit lists every EXIT exactly once and
also orients the public ring. Router policy inherits root; its explicit
priority can be a nonempty subset. Fixed modes require exit; DIRECT, AUTO,
DEFAULT forbid it. All configured EXITs remain valid fixed targets.

`devices` is router-local. Each anonymous device rule identifies a unique LAN
IPv4 without mask. DEFAULT and disabled=true inherit global. Device AUTO without
its own list follows current UCI `main.auto_exit`, including LuCI changes.

`access` is router-local. Each entry identifies a unique IPv4 of a configured
Access user and uses the same six modes plus DEFAULT. The group `policy`
remains trusted/transit authorization, not egress selection. An absent entry
inherits the router global policy. WG/AWG users already have a fixed IPv4.
OpenVPN users require a unique fixed `ip`; every Access user therefore has a
fixed IPv4. A policy entry must reference one of those addresses; otherwise it
is rejected. The generator emits `ifconfig-push` in each CCD file. Client
`.ovpn` profiles do not change. A source IPv4 must identify at most one specific
rule across LAN and Access. Unknown modes and invalid keys must not silently
become fallback policies.

`generate_runtime.py`, `generate_exit.py`, `generate_network.py` and
`generate_firewall.py` generate UCI, IPIP and initial firewall state.
`generate_runtime.py` writes one `access_device` section per configured Access
user with group, user, IPv4, `src` (`TrustedAccess` or `TransitAccess`)
and the policy; users without a matching entry get DEFAULT. Runtime and the
initial firewall generator feed both section kinds through the same policy
logic and use the recorded source zone.
`validate_uci.py` only parses UCI and checks named WAN port rules; exit
correspondence is checked by `validate_runtime_files.py`,
`validate_firewall.py` and `validate_network.py`.
`routing_exit_policy_ids` assigns
10001 + index over sorted EXITs, independent of devices; membership can renumber.
`router_required_exit_hubs` returns all EXITs, not just AUTO choices.
`router_exit_ipip_iface_name` emits ip<EXIT> (Linux ipip-ip<EXIT>, max 15 bytes).
`network.exit10000` is precreated disabled; global mark/table 10000. Runtime
changes its interface and disabled flag, individual firewall rules are dynamic.
Ship runtime, UCI, WAN guard and LuCI package together; partial upgrade unsupported.

`generate_exit.py` precreates `network.exit10000` for the first required EXIT's
IPIP interface and emits one rule per required EXIT with priority 80 and the
per-EXIT policy id as mark and lookup. `generate_runtime.py` emits device
sections sorted by IPv4 address and writes `disabled` only when it is set.
`config_exit_model.py` rejects duplicate exit-direct subnets, countries and
ASNs, requires a non-empty IPv4 CIDR (`strict=False`), a two-letter lowercase
country and an ASN in 1..4294967295, and requires all generated announce
prefixes to share one prefix length without overlap.

## Model and kernel policy boundaries

Observed: `load_exit_policy` inherits a fixed target only if child and parent
modes are identical; changing between fixed modes requires an explicit target.
An explicit list is validated even in non-AUTO mode; root order must contain
all EXITs, router order need not. Device policy has no model parent and needs
an explicit mode. JSON device IP is checked for LAN membership, not for DHCP
availability; network/broadcast/.1 are not explicitly excluded by that loader.
Live UCI `valid_ip` instead checks canonical dotted decimal and rejects first
octet 0, 127 and >=224; it does not check membership in the serving LAN. This
is a validation boundary difference, not permission to route arbitrary clients.
Disabled devices are still validated before being skipped during reconciliation.

`generate_exit.py#build_exit_ipip_interface_block` uses LAN .1 as outer source,
marker's second /31 address as peer, nohostroute=1; Babel must resolve that
peer via infrastructure. Per-EXIT marked tables remain configured independently
of global selection. UID 4453 lookup table 10000 (priority 90) precedes its
conditional unreachable (91); global client mark 10000 lookup has priority
100\. The DoH rule does not classify destination against main/direct sets.
Do not treat router-originated DNS and forwarded client packets identically.

## Observed reconciliation state machine

Owner: `templates/router/files/etc/scripts/exit-route.sh` and procd init script.
`run` reconciles with default 5 s pause, `once` applies once, `status` reads.
`locked`/`apply_all` serialize changes via flock; procd respawns worker.
UCI is read on each apply. `apply_all_inner`:

1. Validate UCI main mode, priority and LAN/Access client rules before changing
   route.
1. `has_babel_target` uses `ip -4 route show <prefix> proto babel`;
   `best_available` walks priority. AUTO fails back immediately on a better
   marker; fixed modes never select another EXIT. No RTT/handshake/Internet
   probe or hysteresis; IPIP can be broken despite an available marker.
1. Reconcile network including DoH guard (priority 91, uidrange 4453,
   unreachable). Absence of guard is an error. Enabled only for global
   EXIT_FAIL_CLOSED. Router-originated traffic normally uses main.
1. Commit/reload network before reconciling firewall. `sync_global_firewall`
   and `sync_device_firewall` apply classification, marks and guards.

DIRECT disables global MARK. AUTO/SPLIT_FAIL_OPEN mark only with selected
EXIT; strict and EXIT_FAIL_OPEN keep MARK when unreachable. Both EXIT modes
remove !direct from MARK and enable direct DROP. Strict modes always enable
WAN guard and enable unavailable DROP when no target. LAN global base rules
are mandatory; absent Access zones skipped. Per-client rules must precede
unmarked global path. `ExitRouteUnavailable*` guards marker loss;
`ExitRouteWanGuard*` and client `_guard` protect when IPIP disappears but
marker remains. Main is exempt, SPLIT strict allows direct. No temporary
transition drops or additional unreachable rules for client policy.

`load_exit_config` requires `main table` and `main interval` to be non-empty
digit strings that are not 0, and at least one exit definition; the route
section name is `exit<table>`. `validate_exit_uci_keys` accepts only
`exit_route.*` records, only `main` as a state section and only the accepted
per-section keys, including `access_device` with group, user, IPv4,
source zone and policy.

## Runtime client mark ownership

`sync_device_firewall` serves `device` and `access_device` records and uses
mark 9999 for explicit WAN selection, including
AUTO and SPLIT_FAIL_OPEN fallback and EXIT_FAIL_OPEN fallback (the latter
retains direct DROP). Without this separate mark, a client override could
fall through to global selection. Fixed strict modes retain the requested
EXIT policy number when its marker disappears. DEFAULT removes the owned
rules; disabled/deleted devices have their managed rule family garbage-collected.
Access rules use the recorded source zone (`TrustedAccess` or
`TransitAccess`); LAN rules retain `lan`. Validation rejects a duplicate
source IPv4 across both section kinds and invalid/missing Access identity.
A missing or invalid source zone is an apply error.
Rule stems derive from source IPv4 with dots replaced by underscores, using
suffixes direct/exit/drop/block/guard. Main overrides are moved to the tail
of firewall sections when necessary; do not treat source order in the JSON
as the final fw4 classification order. Reconciliation is not a full firewall
replacement: missing required global rules abort, unrelated rules remain.
`status` is not protected by the apply lock, can observe an in-progress state,
and emits APPLY=UNKNOWN when neither pending marker nor stored status exists.
The run loop re-reads live interval after each attempt and falls back to 5 s
on invalid config. Reload failures return an apply error and retry.

## Failure and operator interface

Network and firewall commits/reloads are separate, not atomic. A failed stage
stops apply; no rollback. `reload_network_if_needed` and
`reload_firewall_if_needed` record pending files in /tmp before commit and
remove only on successful reload. Next apply retries despite identical UCI;
pending status overrides saved status. Pending survives process restart, not
reboot. `status` returns APPLY=OK|ERROR, ERROR, ACTIVE (configured UCI, not
verified kernel state), per-EXIT reachability and tab-separated HOP
(exit/gateway/interface; first hop only).

LuCI Save & Apply sends config.change; procd reload runs once rather than
restarting worker. Save alone is not apply. After `uci commit exit_route`, use
`reload_config` or `/etc/init.d/exit-route reload`. Live changes are not
imported into JSON and will be lost on regeneration/clean sysupgrade. Remote
EXIT independently enforces guard/NAT; see [firewall](firewall.md).

`require_network_route` aborts apply when the generated `network.exit10000`
route is missing or its table or target differ; the runtime never creates or
repairs it. `validate_exit_uci_keys` rejects an empty `exit_route`
configuration and any UCI record outside `exit_route.*`. `status` also prints
MODE, SELECTED and AUTO_EFFECTIVE, and reports ERROR=network or ERROR=firewall
on a failed stage; ACTIVE values are an exit name, DISABLED or OTHER. `status`
and `once` require exactly one argument and `run` at most one; any other
invocation prints usage and exits 2. `run` traps TERM/INT, logs "service
stopped", exits 0, and logs only the first 400 characters of a failed apply.

## Acceptance

Test all mode x main/direct/other x reachable/unreachable, inheritance,
DEFAULT/disabled, marker present with IPIP absent, and failed reload retry.
Repeat for Access users in TrustedAccess and TransitAccess, including several
different policies in one group, a duplicate source IPv4 across section kinds,
and an invalid source zone. Verify OpenVPN groups receive configured
`ifconfig-push` addresses without changing client profiles.
Trace model -> UCI -> generated rules -> runtime -> actual kernel. Inspect
network and fw4 during transitions; static evidence cannot certify strict
no-leak operation. For APPLY=OK but broken traffic check IPIP, policy table,
rules, actual EXIT WAN and packet path. DoH is a separate consumer; see
[dns](dns.md). No code changes are implied by documented limitations.
