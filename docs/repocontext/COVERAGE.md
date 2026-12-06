# Coverage and verification

Status: PARTIAL semantic BUILD; documentation migration and source-path
inventory complete for the supplied archive. The ten component contracts
consolidate the accepted prior documentation and targeted source inspection.
All material source paths are assigned a primary owner in MANIFEST. This is
not a claim that every branch or every file has been semantically audited.
The manifest SHA-256 values describe the current snapshot only, not a fully
reviewed owner evidence baseline. Revalidate exact source and dependencies
at point of use; unreviewed behavior and runtime remain unknown.

## Owner coverage

| Owner | Paths | Reviewed behavior (partial) | Remaining checks |
| --- | ---: | --- | --- |
| [topology](components/topology.md) | 12 | graph, oriented identities, three allocation groups, ring order, AWG/Babel derivation and MTU | all allocator and option edge cases, live convergence |
| [exit](components/exit.md) | 6 | policy inheritance, selection/availability, marks, reconciliation and guard boundaries | exhaustive policy combinations, actual fw4 reload and failover |
| [access](components/access.md) | 10 | group validation, addresses, ACL generation, key reuse and OpenVPN identity lifecycle | all profile/ACL branches, real clients and certificate revocation |
| [firewall](components/firewall.md) | 7 | generated chain order, exact subnet union, accounting, NAT, runtime hook/guard limits | restore error paths and live shared-host Docker/nDPI behavior |
| [dns](components/dns.md) | 4 | domain normalization, selection and independent DoH recovery, restart failure boundary | parser edge cases, real ubus/DoH failures |
| [provisioning](components/provisioning.md) | 36 | config parsing/schema timing, generation phases, cleanup/material ownership | all sync/validator/build paths, full generation and firmware |
| [server-deployment](components/server-deployment.md) | 8 | SSH bootstrap, collision checks, staged apply, ownership and failure limits | real repeat deploy, reboot, shared host and partial apply failures |
| [materials](components/materials.md) | 9 | marker/authentication, reuse/cache, force and temp-file boundaries | full cryptographic/SSH tools and key lifecycle execution |
| [monitoring](components/monitoring.md) | 13 | sample protocol, epoch/cursor, transaction, rates, collector and dashboard boundaries | live counters, SSH interruptions, Docker/Grafana |
| [operations](components/operations.md) | 29 | target selection, SSH retry, watchdog and link measurement contracts | all renderer, remote command and scheduling paths, real timing |

Inventory: 134 material paths mapped to ten owners (includes LICENSE,
.gitignore, templates, config and first-party assets). README and RepoContext
are documents, not implementation paths. AGENTS.md and .agents/ are local
workflow instructions, also excluded from the runtime source snapshot. Generated `topology/topology-2d.html`,
`topology/topology-2d.svg`, `topology/topology-3d.html` retained for demonstration;
excluded from source fingerprints/semantic ownership, produced by operations.
No device-specific generated trees, firmware, package cache, runtime history,
real keys or live hosts supplied. Do not copy secret values into the pack.

## Checks executed on the previous source-identical candidate

- `./tools/check_config_coverage.py`: 119/119, no missing entries.
- Python `ast.parse`: 99 files; BusyBox `ash -n`: 14 public shell files.
- JSON parsing: config and three Grafana dashboards, pass.
- `collect_traffic.main()` mocked SSH, real demo config and temporary SQLite:
  `--watch` without selection (5 EXITs), one EXIT, comma-separated two EXITs;
  all selected exactly as expected and imported a complete mock frame.
  The test stopped at the first sleep, no network/target execution.
- Old bug: `selected_servers(cfg, [""])` selected no EXIT; omitted option now
  passes `[]`. No other runtime source edits. Demo model loading in the test
  generated a local disposable master key, not included in the repository.
- Markdown local links, ASCII pack, snapshot hashes and archive inventory
  checked during packaging. No claims of remote build or deployment success.

## Focused contract review (source-identical documentation update)

The ten owners were expanded from source inspection, with additional algorithm,
error-path and producer/consumer anchors. The review does not certify every
material path. No new runtime or dependency changes; source hashes remain a
snapshot, not a fully reviewed evidence baseline.

Executed offline against the supplied demo configuration and implementation:

- `python -B ./tools/check_config_coverage.py`: 119/119, no missing entries.
- Graph and allocator functions: 84 unique /31 networks in the infrastructure
  pool across base links, EXIT ring and reverse links; two-node ring has one
  edge; repeat allocation identical. AWG shared header key deterministic
  across directions with an in-memory test master key (no real keys used).
- `server_client_networks`, `server_exit_subnets`, `traffic_ranges`,
  `build_server_firewall`: exact union of 16 client networks, two /16
  accounting ranges; all five EXITs checked for egress rules, NAT and order
  of BitTorrent drop before accounting/accept. ListenPort read from a
  temporary synthetic AWG configuration; no netfilter execution.
- `check_routes` and `check_nat_ports`: default and unrelated route accepted;
  overlapping foreign route and UDP DNAT range rejected.
- `selected_servers`: omitted selection, case-insensitive single name and
  comma-separated pair select expected EXITs. No SSH or network access.
- `unique_json_pairs`, `validate_config_known_keys`: duplicate JSON and
  unknown schema key rejected by their respective checks.
- `traffic.open_db(':memory:')` / `import_history`: 1200 bytes in 60 s
  yields 160 bit/s; duplicate timestamp ignored; incomplete later frame
  rolls back earlier new frame in same response; epoch/boot change excludes
  rate interval. No Grafana or remote execution.

These are temporary checks, not a persistent regression test suite. The
self-contained workflow remains RepoContext 0.6.1 and AGENTS.md; its source
references and runtime snapshot were retained unchanged.

## Review navigation (same-session checks, not independent cold starts)

- Change EXIT mode: INDEX -> exit -> firewall/provisioning; compare schema,
  loader, generated UCI and runtime mode handling. Acceptance must include
  unavailable target and strict WAN guard behavior on target OpenWrt.
- Add Access /24: INDEX -> access -> firewall/monitoring -> server deployment;
  use server_client_networks, server_exit_subnets and traffic_ranges, verify
  exact union and both directions, plus collision preflight.
- Diagnose a missing Grafana graph: INDEX -> monitoring -> operations;
  inspect sample history/epoch and collector cursor, two complete samples,
  SQLite view, dashboard variable filters and datasource permissions.

No new standalone regression files added. Remaining verification: full runtime,
formatter suite (black, ruff, ShellCheck, shfmt), firmware generation,
Docker startup and target tests were not run in this review. A complete
semantic BUILD still needs the remaining checks above, especially high-risk
firewall, deployment, configuration validation and generated output contracts.
