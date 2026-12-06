# Project context

OpenWrt Spine-Leaf Mesh Builder generates a routed L3 fabric from one
`config.json`, shared router/server templates and Python generators. OpenWrt

> =25.12 apk ImageBuilder and AWG 3.1; Linux EXIT on Ubuntu with systemd >=248
> and already active/enabled systemd-networkd. The management/build host is
> Linux (Arch is the documented setup). Python, SSH and external build tools
> are host dependencies; target router runtime uses OpenWrt and shell/procd.
> No central process is required for packet forwarding after deployment.

## Required global invariants

- KISS/YAGNI: simplest sufficient behavior, no speculative daemons or abstractions.
- Declarative source and generated outputs are distinct; modify the source.
  Preserve user customization before the bootstrap marker and reusable key
  material on ordinary generation. Do not silently discard unknown node dirs.
- Encrypted infrastructure links and Babel routing are independent of EXIT
  endpoint choice and ACLs. Keep LAN/Access/service prefixes nonoverlapping.
  Fixed topology is a spine ring plus leaf-spine links, EXIT connections and
  public EXIT ring. NAT nodes initiate outbound links; no dynamic peer discovery.
- `main` exceptions outrank `direct`; per-LAN-device IPv4 policy outranks
  global EXIT policy. Strict modes must not fall back to WAN for protected
  destinations. Server independently guards main/direct and detected BitTorrent.
  IPv6 does not have equivalent EXIT policy. Network/firewall application
  is not atomic; do not claim a tested no-leak guarantee from static checks.
- IPIP over AWG decouples transport path from egress. Babel marker presence
  is reachability, not internet health. Changing EXIT can break connections.
- Linux EXIT deployment coexists with unrelated services. Preserve foreign
  keys, paths, interfaces, firewall, Docker/VPN; preflight conflicts abort.
  Do not reboot or enable networkd automatically. No automatic rollback.
- Monitoring measures accepted IPv4 through EXIT, not DIRECT or all mesh
  traffic. EXIT retains 7 days; manual host collector pulls over SSH into
  SQLite. No router agent, new EXIT monitoring port or host collector service.
  Grafana optional, read-only database, no SSH credentials in container.
- Never disclose real keys, decrypted staging data or credentials in logs/docs.
  Ordinary generation preserves identity; `--force` changes only infrastructure
  key material. Example config is illustrative, not production credentials.

## Entry points and data flow

`generate_configs.py` validates model, resolves dependencies, cleans derived
files preserving owned material, generates, prepares SSH keys, validates
artifacts, and reports unmanaged files. `--clean` and `--update-packages` are
standalone modes. `build_router_images.py` builds firmware; `upgrade_routers.py`
uses clean sysupgrade, not automatic live settings import. `deploy_servers.py`
prepares missing dependencies then activates via independent systemd unit;
`--check` preflight, `--undeploy` owned-resource removal.

Packet flow: client ACL -> effective destination classification/EXIT policy
-> ordinary routing or IPIP -> encrypted AWG/Babel path -> EXIT guard -> NAT.
Babel can reroute within the same EXIT without changing its external NAT IP.
OpenWrt reconciles EXIT and DNS locally and uses a separate ping watchdog.
Linux systemd target owns network, AWG, Babel, guard and snapshot timers.

Monitoring flow: ipset counters and host proc/sysfs -> compressed EXIT TSV
frames -> SSH history -> SQLite rates/views -> CSV or Grafana dashboards.
Link-speed collection and topology rendering are separate, on-demand tools;
not a live topology health monitor or bandwidth-aware routing controller.

## Development and verification

Use [INDEX](INDEX.md) to load scoped contracts, compare snapshot and owner
paths in MANIFEST, read source and relevant consumers/validators. Relative
imports inside `tools`; root CLI entrypoints stable. Maintain model, schema,
generator, runtime and validators together. Shell is portable sh/BusyBox ash
where used; Python/shell lines follow project 100-character policy. README
Russian with equivalent English/Russian introduction; technical contracts
English ASCII. Existing approved requirements take precedence over observed
implementation; record conflicts and uncertainty, not inferred intent.

`./tools/check_config_coverage.py` checks declared JSON examples, not runtime.
`python3 -m tools.validate` checks generated artifacts and requires generation.
`./generate_configs.py --skip-direct-downloads` still needs required APKs.
Full verification requires actual firmware, netfilter, systemd and network
behavior. See [COVERAGE](COVERAGE.md) for precise release review scope.
