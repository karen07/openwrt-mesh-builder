# System context

The project generates a routed L3 network from config.json and shared
OpenWrt/Linux templates. OpenWrt >=25.12 apk ImageBuilder and AWG 3.1;
Ubuntu EXIT with systemd >=248 and active/enabled systemd-networkd. Linux
management host (Arch documented). Python, SSH and external build tools are
host dependencies; target OpenWrt uses shell/procd, EXIT uses systemd.
The network continues forwarding without the management host.

## Required invariants

- KISS/YAGNI: minimum sufficient complexity, no speculative parallel runtime.
- Config/model/templates are source; generated node trees are derived. Preserve
  reusable keys in `materials/` and user scripts in `custom/`. Replace all
  of `generated/` on normal generation. Only layout_version 2 is accepted;
  the explicitly invoked migration tool is the sole v1 reader.
  Track generated node trees in private Git after successful generation; never
  publish real generated artifacts in the public repository.
- Fixed infrastructure graph: leaf-spine links, spine ring, public EXIT links,
  reverse EXIT-spine links and public EXIT ring. NAT initiates outbound links.
  LAN/Access/service pools do not overlap. AWG encrypted transport, Babel
  routing, ACL and EXIT policy are separate; no dynamic peer discovery.
- Main routing exceptions outrank direct; per-LAN-device IPv4 rules outrank
  global EXIT. Strict modes block protected fallback to WAN. EXIT independently
  guards main/direct and detected BitTorrent. IPv6 has no equivalent EXIT
  policy. Network/firewall reload is not atomic; do not claim no-leak proof.
- IPIP over AWG decouples egress endpoint from transport path. Babel marker
  is reachability, not Internet health. EXIT change can break sessions.
- Shared VPS: preserve foreign firewall, routes, keys, files and services.
  Preflight conflicts abort. Do not enable networkd or reboot automatically.
  No automatic rollback; uncertain apply must not be blindly repeated.
- Monitor accepted IPv4 through EXIT, not DIRECT or all mesh. EXIT history
  retained seven days; host SSH collector to SQLite (operator-run or optional
  systemd user service), optional read-only Grafana. No router agent, new EXIT
  port, mandatory host collector service, central log collector or live link
  controller.
- Ordinary generation retains valid keys; force rotates infrastructure only.
  All configured master-key and SSH key locations are outside the repository.
  Never disclose decrypted credentials or material. Demo is not production.

## Operational contract

Required/accepted by the operator in OWMB design discussions: clean full
router and server redeploys typically every 2-4 weeks, with manual recovery
and reboot when appropriate. No automatic legacy migration or rollback.
Preserve permanent keys, user identity, and foreign host resources regardless
of the redeployment horizon. Keep current routing policy, exit selection and
DNS upstreams observable through LuCI where possible; CLI is secondary.

Target operational availability: 99.9% over 30 days (43 min 12 sec of
unplanned downtime). Exclude agreed planned maintenance; this is a design
target, not measured availability or a guarantee. Internet access, DNS and
mesh connectivity are the primary services; monitoring may target 99%
(7 h 12 min per 30 days). Individual EXIT failure is allowed; prefer existing
automatic failover. Generation, builds and deployment are operator workflows,
not continuous availability services. Preserve mandatory security, key and
firewall invariants regardless of the availability budget. No new recovery
mechanisms solely to improve a hypothetical availability figure. Measurement
and attribution of external ISP, power and hardware failures remain open.

Choose the simplest adequate failure response. Rare, noncritical failures
may be logged without automatic recovery when a clean redeploy or manual
repair is practical. Routine external failures may warrant bounded retry or
explicit failure. Do not infer approval for an individual unchecked failure
from this general policy. Security, irreversible loss, and invariant violations
are not accepted merely because unlikely. Existing established/related flows
may outlive an EXIT policy change; preserve fw4 enforcement for new flows.
DNS failover prioritizes availability (fail-open) rather than denying national
DNS access. See the respective owners for exact behavior. The specific
v2 transition retains the v1 DNS worker and infinite DoH respawn patch.

## Operational flows

Generation: `scripts/generate_configs.py` resolves config/model and external
packages, deletes `generated/`, copies `templates/`, generates node artifacts
using permanent materials, ensures SSH identity, validates and reports changes.
`packages/local/` holds persistent operator APKs; both package branches are
versioned in private Git. Sanitize removes cache, not local APKs; restore
committed cache before generation to avoid new downloads. `--update-packages`
is standalone and preserves local APKs. `scripts/migrate_layout.py` builds a separate
v2 overlay without changing its v1 source; never called by normal generation.
Public endpoint and mesh hub role are independent; Access WG/AWG IPs and
OpenVPN CNs are explicit. `97-owmb-defaults`, `98-owmb-router`, optional
`99-owmb-custom` run in native uci-defaults order. CA keys never enter the
generated router image. `scripts/build_router_images.py` builds firmware;
`scripts/upgrade_routers.py` performs clean sysupgrade, not live settings
import. `scripts/deploy_servers.py` checks environment,
key access and conflicts, prepares missing dependencies, then independently
activates via systemd. --check temporary preflight; --undeploy owned removal.

Data plane: client ACL -> main/direct/effective EXIT policy -> ordinary
routing or IPIP -> AWG/Babel path -> EXIT guard -> NAT. Reverse conntrack
restores client destination. Same-EXIT reroute may preserve NAT endpoint.

Control plane: OpenWrt EXIT and DNS reconcile installed UCI; DoH recovery
shares DNS worker; separate ping watchdog handles prolonged connectivity
loss. Linux target owns network, AWG, Babel and guard/snapshot timers.

Monitoring: ipset and proc/sysfs -> complete compressed EXIT TSV frames ->
SSH history -> SQLite rates/views -> Grafana. Link speed collection
and topology rendering are on-demand, not live health or routing inputs.

## Development and evidence

Read [INDEX](INDEX.md), scoped owners, source/dependencies and validators.
Accepted contract vs observed code vs runtime evidence must remain distinct.
Use `tools/default.py` for implementation-owned constants. Maintain relative
imports and CLI conventions; shell and Python lines \<=100 characters.
README Russian with equivalent English/Russian introduction; technical
contracts English ASCII. See [AGENTS](../../AGENTS.md).

`./tools/check_config_coverage.py` validates the model and reports schema and
selected scenario coverage, not tests of runtime; `python3 -m tools.validate`
checks generated artifacts. `--skip-direct-downloads` is rejected because
direct.txt would be empty. Firmware, netfilter, systemd, Docker and actual
packet tests are separate from host/static verification. See
[COVERAGE](COVERAGE.md) for review scope and gaps. No automatic refactor.
