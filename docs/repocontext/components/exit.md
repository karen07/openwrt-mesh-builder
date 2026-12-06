# IPv4 EXIT policy and reconciliation

Required: choose internet egress independently from transport routing. The
ordinary table (`main`) has priority over `direct`, even on overlap. `main`
contains permanent exceptions including internal destinations; it is not
synonymous with WAN. `direct.txt` is dynamically refreshed. Other IPv4
traffic follows the effective mode:

| Mode | main | direct | Other, reachable | Other, unreachable |
| --- | --- | --- | --- | --- |
| DIRECT | main | WAN | WAN | WAN |
| AUTO | main | WAN | first reachable EXIT | next EXIT or WAN |
| SPLIT_FAIL_OPEN | main | WAN | fixed EXIT | WAN |
| SPLIT_FAIL_CLOSED | main | WAN | fixed EXIT | DROP |
| EXIT_FAIL_OPEN | main | DROP | fixed EXIT | WAN |
| EXIT_FAIL_CLOSED | main | DROP | fixed EXIT | DROP |

## Configuration and precedence

`config.json` top-level `exit_route`: `mode`, `exit`, `auto_exit`. Default
AUTO; omitted priority means all EXITs in name order. Explicit global AUTO
order contains every EXIT exactly once and also orients the public EXIT ring.
Router `exit_route` inherits global policy; local `auto_exit` may be a nonempty
subset. `devices` is router-local only. A device is an anonymous UCI section
identified by a unique IPv4 in its LAN, no mask. `DEFAULT` is device-only;
`disabled: true` also inherits global behavior. Device AUTO without a list
inherits current `main.auto_exit` dynamically, including LuCI edits. Fixed
modes require `exit`; DIRECT/AUTO/DEFAULT forbid it. All EXITs remain valid
fixed targets regardless of local AUTO order. Access traffic uses global mode;
per-device rules are for LAN IPv4, not authenticated VPN identities. Unknown
options and modes are errors, never silently normalized to another policy.

Sources: `tools/config_exit_model.py`, `config_schema.py`, `generate_runtime.py`,
`generate_exit.py`, `generate_network.py`, `generate_firewall.py`, `validate_uci.py`.
Generator creates infrastructure and per-EXIT IPIP routes/tables; main
route `network.exit10000` is precreated disabled, with global mark/table 10000.
Runtime changes its interface and disabled state rather than recreating it;
individual firewall rules are dynamic. Ship the runtime, UCI, WanGuard rules
and LuCI package together. A partial upgrade is unsupported.

## Runtime contract

`routers/example/files/etc/scripts/exit-route.sh`:
`run` periodically reconciles (5 s default), `once` reconciles once, `status`
reads state. No duplicate configuration-changing CLI. UCI is reloaded each
apply. `locked`/`apply_all` serialize concurrent work via `flock`; procd respawns
the worker. `has_babel_target` checks marker route, `best_available` walks
priority order. AUTO can fail back immediately on a higher-priority marker;
fixed modes never silently select another EXIT. No internet probe or extra
hysteresis. Router-originated traffic normally uses ordinary routing; DoH
has separate global EXIT policy. See [dns](dns.md).

`sync_global_firewall` and `sync_device_firewall` reconcile classification,
marks, drops and strict WAN guards. `ExitRouteUnavailable*` blocks strict
traffic on marker loss; `ExitRouteWanGuard*` / per-device `_guard` block
fallback to WAN even if an IPIP route disappears while marker remains.
`main` remains exempt; SPLIT strict still allows `direct`. No temporary
transition drops or extra unreachable ip rules. Network and firewall commits
and reloads are separate, not atomic. A failed commit/reload leaves a pending
marker in `/tmp`; the next apply retries commit and reload even if UCI is
unchanged. Clear it only after successful reload. Markers survive process
restart, not reboot. `status` reports `APPLY=OK|ERROR`, `ERROR`, `ACTIVE`
(configured UCI route, not verified kernel state), per-EXIT reachability and
`HOP` tab-separated exit/gateway/interface (first hop only).

LuCI standard Save & Apply sends config.change; procd reload runs `once`
without restarting the worker. Save alone does not apply; after manual
`uci commit exit_route`, use `reload_config` or `/etc/init.d/exit-route reload`.
Live UCI is not imported back into `config.json` and is lost on regeneration
or clean sysupgrade. The remote EXIT enforces its own guard and NAT, see
[firewall](firewall.md).

Acceptance: exercise every mode for main/direct/other, reachable/unreachable,
global/device/default/disabled, marker present with IPIP absent, and failed
commit/reload retry. Inspect actual fw4 order and kernel routing during changes;
static review cannot certify absence of transient leaks. IPv6 equivalent
EXIT policy is not implemented. See the README for human-readable flowchart.

## Reconciliation ordering and partial failures (observed)

`config_exit_model.py#routing_exit_policy_ids` assigns 10001 + index over sorted
EXITs, independent of the number of devices. Membership changes can renumber
later entries. `router_required_exit_hubs` returns all EXITs, not just AUTO
choices. `router_exit_ipip_iface_name` emits `ip<EXIT>`; Linux adds `ipip-`,
so the EXIT name length limit protects the 15-byte interface-name limit.

`exit-route.sh#apply_all_inner` validates UCI, main mode, AUTO order and device
rules before altering the route. It selects by `ip -4 route show <prefix> proto babel`, not by IPIP interface state, handshake age or RTT. The generated
DoH guard is found by priority 91, uidrange 4453 and action unreachable; absence
is an error. It is enabled for global EXIT_FAIL_CLOSED only. Then network UCI
is reconciled, committed and reloaded before firewall reconciliation. Failure
stops the current apply and records stage configuration/network/firewall; it
is not an atomic rollback. `reload_network_if_needed` and
`reload_firewall_if_needed` set pending files before commit and remove them only
after successful reload. Pending status takes precedence over saved status.

`sync_global_firewall`: DIRECT disables global MARK; AUTO/SPLIT_FAIL_OPEN mark
only with a selected target; strict and EXIT_FAIL_OPEN keep the MARK even when
unreachable. Both EXIT modes remove `!direct` from the MARK and enable direct
DROP; strict modes always enable WAN guard, and enable unavailable DROP when
no target. LAN global base rules are mandatory; absent Access zones are skipped.
Per-device rules must be evaluated before the unmarked global path. Review
`generate_firewall.py#build_initial_device_firewall_blocks` and runtime
`sync_device_firewall` together when changing policy. No ping-based selection.

Diagnostic: an APPLY=OK / ACTIVE EXIT with broken traffic needs actual IPIP,
policy table, rules and EXIT WAN checks, not just a marker probe. For a failed
reload inspect the pending stage, UCI and kernel state before retrying. Strict
no-leak guarantees across reload require live packet-level tests.
