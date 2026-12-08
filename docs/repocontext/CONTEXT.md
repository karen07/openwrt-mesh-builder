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
  reusable keys and user bootstrap customization; refuse unknown node dirs.
  Clean alone is not deployable. Current implementation only: no old-format
  readers, automatic migrations or historical cleanup branches.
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
  retained seven days; manual host SSH collector to SQLite, optional read-only
  Grafana. No router agent, new EXIT port, mandatory host collector service,
  central log collector or live link controller.
- Ordinary generation retains valid keys; force rotates infrastructure only.
  Never disclose decrypted credentials or material. Demo is not production.

## Operational flows

Generation: config/schema/model -> dependency resolution -> clean retaining
material -> template sync -> per-node artifacts -> SSH identity -> validation
-> report. `generate_configs.py`; clean and update-packages standalone.
`build_router_images.py` builds firmware; `upgrade_routers.py` performs clean
sysupgrade, not live settings import. `deploy_servers.py` checks environment,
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

`./tools/check_config_coverage.py` is schema example coverage, not tests of
runtime; `python3 -m tools.validate` checks generated artifacts. Skip-direct-
downloads still requires APK. Firmware, netfilter, systemd, Docker and actual
packet tests are separate from host/static verification. See
[COVERAGE](COVERAGE.md) for review scope and gaps. No automatic refactor.
