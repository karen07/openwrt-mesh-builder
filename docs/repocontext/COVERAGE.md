# Coverage and evidence

Status: COMPLETE source snapshot hash synchronization; PARTIAL scoped semantic
SYNC. Current-only policy review covers nine source changes in provisioning
and server deployment; latest scoped review covers dead definitions and APK
metadata simplification. Other
owner baselines retained; revalidate dependencies
at point of use. No live target certification.

## Independent coverage dimensions

- Inventory and primary source ownership: 133/133 paths, 10/10 owners.
- Freshness: 133/133 current snapshot and owner-path hashes match; the sorted
  path fingerprint was recomputed. Hash equality is not semantic completeness.
- Static semantic review: two changed owners received targeted review;
  unchanged owner paths retain prior evidence. Complete cross-owner semantic
  revalidation remains outstanding.
- Runtime verification: no target execution in this pass; all live acceptance
  scenarios remain outstanding.

## Owner coverage

| Owner | Paths | Static status | Material behavior covered | Remaining static review |
| --- | ---: | --- | --- | --- |
| [topology](components/topology.md) | 12 | reviewed | graph, oriented identities, allocation groups/reservations, ring, AWG/Babel, MTU and correspondence | none identified in scoped contract |
| [exit](components/exit.md) | 6 | partial (targeted SYNC) | inheritance, selection, marks, UCI validation, pending reload, DoH policy, guard boundaries | full dependency revalidation pending |
| [access](components/access.md) | 10 | reviewed | groups, address/identity, ACL expansion, WG/AWG and TCP OpenVPN validators, firstboot Wi-Fi | none identified in scoped contract |
| [firewall](components/firewall.md) | 7 | partial (targeted SYNC) | chain order, exact subnet union, restore/cleanup failures, generator/validator correspondence | full dependency revalidation pending |
| [dns](components/dns.md) | 4 | reviewed | registry parser, provider suffixes, upstream selection, stale rules, DoH recovery/lifecycle | none identified in scoped contract |
| [provisioning](components/provisioning.md) | 36 | partial (targeted SYNC) | schema, clean, sync/managed blocks, APK, firmware, upgrade, validator boundaries | full dependency revalidation pending |
| [server-deployment](components/server-deployment.md) | 8 | partial (targeted SYNC) | preflight, dependency reuse/install, apply/remove, shared-host ownership and partial failure | full dependency revalidation pending |
| [materials](components/materials.md) | 9 | reviewed | crypto markers, reuse/cache, PKI/SSH tooling, transforms, validator and trust limits | none identified in scoped contract |
| [monitoring](components/monitoring.md) | 12 | partial (targeted SYNC) | producer failure, history, epoch/cursor, SQL imports/views, Grafana queries and deployment | full dependency revalidation pending |
| [operations](components/operations.md) | 29 | reviewed | SSH/command failures, scheduler, measured/plan data, 2D/3D render and watchdog | none identified in scoped contract |

## Exclusions

Inventory includes LICENSE, .gitignore, templates, config and first-party
assets. README and RepoContext are documents, not implementation paths.
AGENTS.md and .agents/ are local workflow instructions excluded from runtime
fingerprint. Generated topology/topology-2d.html, topology/topology-2d.svg and
topology/topology-3d.html are retained demonstrations; their generator is
in scope. No device-specific generated trees, firmware, package cache,
runtime history, real keys or live hosts supplied. Never copy secret values.

## Current verification: current-code pruning

- Removed 13 unreferenced constants and one unreferenced top-level function
  after repository-wide reference search. No runtime files or entrypoints deleted.
- APK identity now comes exclusively from `apk adbdump --format json`, using
  the nested info object. No manifest fallback or flat-text parser. The
  upstream 3.x JSON option and package schema were checked; 11 mocked
  cases passed (including nested path names, noarch and rejection cases).
  Actual apk executable and package files unavailable in this environment.
- Updated two diagnostic example paths only; configured SSH and key paths
  unchanged. Current bootstrap parsers, failover and ownership retained.
- Model built for nine routers and five EXITs; 48 generated AWG drop-ins
  checked for both shared-lock commands. Demo material key created in the
  isolated test home and removed, not included in the archive.
- Python AST 98/98, BusyBox ash syntax 14/14, JSON 5/5, root CLI help 10/10,
  config example coverage 119/119. No live targets, actual APK generation,
  firmware build or full integration run. Static name search is not proof
  of absence of all unreachable code. Only affected owner hashes refreshed.

## Prior verification: Grafana navigation

- Overview and EXIT Details subnet links open Device Traffic with selected
  EXITs, subnet and IP=All. Device links preserve EXITs and explicit time bounds;
  Device Traffic self-links also preserve subnet. EXIT row links select one EXIT.
  Overview count stats use integer display. SQL and storage unchanged.
- Offline synthetic SQLite: 114 dashboard/variable query executions across
  three filter sets; four exact aggregate/filter totals matched. Eight links
  checked with 20 simulated URL substitutions (single/multi/All as supported).
  Simulation does not execute Grafana variable interpolation or browser UI.
- Source snapshot: 133/133 hashes verified before change; only three dashboard
  hashes changed. Monitoring owner refreshed for navigation; other evidence
  retained. AST 98 Python, JSON 5, config example coverage 119/119 passed.
- No real Grafana/Docker, live deploy, firmware or end-to-end network tests.
  Current-only policy remains; no server or router implementation changes.

## Prior verification: strict current-only recheck

- Compared the current-only archive to stable and searched executable source
  and templates for historic names from the supplied Git history. No named
  legacy reader, migration or historical cleanup branch found. Generic
  current-state cleanup, dependency compatibility and operator safety remain.
- Staged file inventory and installed manifest must exactly match the current
  generated set. Checked five synthetic EXIT stage trees built from templates
  and runtime generators (placeholder AWG configs and IP lists); extra/missing
  files, foreign/incomplete/extra/manifestless ownership rejected. Fresh and
  matching ownership accepted. All 48 AWG drop-ins retain the shared lock.
- Model builder validates current schema before cleanup; current example and
  rejection of unknown root/router/EXIT fields tested. No old-format-specific
  branch for nested AUTO entries; all non-string entries fail current shape.
- Mocked stop_mesh normal, retry, persistent error, foreign link kind and active
  unit cases passed. No real host commands executed. Syntax: 98 Python,
  14 BusyBox shell, 5 JSON; 10 root CLI help commands; schema coverage 119/119.
- Full generation, real keys, APK downloads, firmware and live deploy/reboot/
  undeploy not run. Review is scoped to current-only behavior, not a proof of
  absence of all bugs. Local workflow instructions are not runtime code.

## Prior verification: current implementation only

- Removed manifestless ownership inference, historical firewall fallback,
  RC-specific shutdown branch, named obsolete generated layout cleanup/checks,
  old DoH marker alternative and historical package index names. Retain the
  current Babel PID safety check and current material validation.
- Current demo stage contract checked against expected generated paths for
  all five servers; missing NAT file rejected. All 48 AWG drop-ins retain
  the common lock. Fresh/current ownership accepted; manifestless,
  incomplete and foreign manifests rejected using temporary files.
- Synthetic current encrypted marker survives repeated clean; disposable
  malformed output and extra artifact removed. Marker syntax only, not
  actual cryptographic authentication.
- Mocked stop_mesh normal/retry/failure checks pass, preserve foreign links
  and retain firewall on persistent retry failure. Five canonical Babel
  configurations pass, appended invalid directive fails as expected.
- CLI imports/help, schema examples 119/119, AST 98 Python files, BusyBox
  ash syntax 14 scripts and JSON parsing 5 files pass. No APK download,
  full generation, real SSH, systemd or target execution in this pass.

## Prior verification: redeploy recovery

- Scoped change: `server_deploy_guard.py` stops owned AWG services sequentially
  before stopping the target/network service, checks stopped state and retries
  remaining owned interfaces under the common AWG lock. All configured AWG
  units inactive is now an apply error; partial activation remains a warning.
- Mocked stop_mesh scenarios passed: normal stop, two failed stops with
  leftover links, failed retry, foreign interface type, unit still active.
  Failure cases never reach network-down; unrelated interfaces survive.
- Mocked apply passed: empty aliases, all active, partially active, none active
  (expected failure). No real host commands executed in these tests.
- Python AST parse and config example coverage 119/119 passed. Live systemd,
  redeploy, reboot and undeploy remain unverified. No transactional recovery,
  key rotation, NAT guard or ipset ownership changes in this scope.

## Prior verification: AWG lifecycle serialization

- Scoped change: `generate_server_runtime.py#build_server_network_files` wraps
  owned instance ExecStart and ExecStop with a common flock. Existing
  `validate_server_env` compares all generated network files exactly;
  prepare-server.sh already checks flock. No dependency or ownership changes.
- Demo generation in memory: all 48 AWG drop-ins on five EXITs contain both
  reset directives, the same lock path and unchanged unit dependencies;
  empty alias sets produce no AWG drop-ins. No full generation/deploy.
- Twelve concurrent local flock workers serialized without overlap; child
  exit status 17 propagated. Synthetic workers, not actual AWG/systemd.
- `python -B tools/check_config_coverage.py`: 119/119, missing 0.
- `ast.parse`: 98 Python files. Source snapshot and affected owner hash
  refreshed; unrelated owner baselines retained. Shared-host redeploy,
  shutdown/reboot and external interface churn remain live checks.

## Prior verification: snapshot synchronization

- Recomputed all 133 SHA-256 hashes and fingerprint; 13 changed paths in exit
  (1), firewall (1), provisioning (4), deployment (4), monitoring (3).
- Exact source inventory and non-overlapping owner partition verified.
- Reviewed changed-source contract anchors for policy, schema, generation and
  generated paths, shared-host deployment, accounting and SQLite ingestion.
  Old source content is not available for a semantic diff. No full dependency
  closure or live acceptance claimed.
- `python -B tools/check_config_coverage.py`: 119/119, missing 0.
- `ast.parse`: 98 Python files; BusyBox `ash -n`: 14 shell entrypoints;
  JSON parsing: 5 files.
- Companion router-autoinstall archive: all four scripts passed `ash -n`.
  Isolated import/export preserved shared source bytes and config.json.
  Real demo `sanitize.sh` removed generated images and ImageBuilder cache
  while retaining config, monitoring and link-speed data. A failed cleanup
  preserved images. No real private keys or live nodes tested.

## Prior verification: semantic review completion

- Source snapshot: 133/133 SHA-256, exact non-overlapping owner partition,
  unchanged sorted-path fingerprint; no source changes.
- `python -B tools/check_config_coverage.py`: 119/119, missing 0.
- `ast.parse`: 98 Python files; BusyBox `ash -n`: 14 shell entrypoints;
  JSON parsing: 5 files.
- `tools.traffic` synthetic in-memory SQLite: two EXITs, four samples each;
  duplicate imports ignored, 1200 bytes / 60 s -> 160 bit/s, epoch change
  excludes rate, CPU ratio checked. Executed all 38 dashboard SQL statements
  (including template queries) with explicit synthetic replacements for
  Grafana variables: Overview 10, EXIT Details 17, Device Traffic 11. All
  executed successfully. This is SQL/schema verification, not plugin UI test.
- Static owner/dependency navigation: Access change -> Access/firewall/
  materials/provisioning; failed restore -> firewall/deployment/monitoring;
  failed firmware build -> provisioning/materials/operations; missing rates
  -> monitoring/firewall/operations. Owners now describe failure boundaries
  and relevant source anchors. Same-session review, not independent cold start.
- No OpenWrt, EXIT, external package build, browser or Grafana execution.
  No changes to code or previous source fingerprint.

## Prior scoped verification: reporting CLI removal

- Retired the standalone CSV reporting CLI and its documentation. Grafana
  remains the reporting interface; no changes to collection, SQL schema/views,
  dashboards, provisioning or existing history.
- Revalidated 133 retained source hashes, ownership and current fingerprint.
- No remaining references to the retired entrypoint in the repository.
- `python -B tools/check_config_coverage.py`: 119/119, missing 0.
- `ast.parse`: 98 Python files; BusyBox `ash -n`: 14 shell entrypoints;
  JSON parsing: 5 files.
- In-memory SQLite: 1200-byte delta in 60 s gives 160 bit/s and 0.2 packet/s;
  duplicate history import adds no samples; active IP view returns one IP.
- No target execution or Grafana container startup.
- Monitoring was partial at removal; its remaining contract gaps are addressed
  in the subsequent semantic review.

## Prior offline verification (before reporting CLI removal)

- `python -B tools/check_config_coverage.py`: 119/119, missing 0.
- `ast.parse`: 99 Python files; BusyBox `ash -n`: 14 shell entrypoints.
- JSON parsing: 5 files (config, three dashboards and manifest).
- Recomputed 134 source SHA-256 hashes and sorted-path fingerprint.
- Synthetic country registry checks: delegated IDN filtering and ordering,
  gb/uk mapping, duplicate requested country/unknown country handling,
  missing variant header and incomplete registry rejection (5 assertions
  or exception checks). No registry network access or real target execution.
- Local document links and archive scope checked; only documentation changes.

## Prior evidence on retained implementation

The following checks were recorded in the supplied baseline's COVERAGE.
They were not rerun in this rebuild, except schema coverage above. They
remain historical evidence on retained source, not a new test result.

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

The earlier baseline also recorded mocked SSH collection for omitted, single
and comma-separated server selection. No actual target execution in that test.

## Retrieval and acceptance

For an EXIT mode change load exit, topology, firewall and provisioning;
trace schema to generated UCI and policy reconciliation, then test unavailable
EXIT and strict WAN protection. For Access subnet changes load access,
firewall, monitoring and deployment; check exact network union and collision
preflight. For missing Grafana data load monitoring and operations; follow
sample history, epoch, cursor, SQLite rates and datasource access.
These are same-session navigation checks, not independent cold starts.

The prior scoped review closed the seven earlier targeted gaps. Retain the
observed limitations in owner docs; no source changes or runtime certification.
Reopen the relevant owner and source for each subsequent implementation task.

Live acceptance remains independent: allocator execution and Babel convergence,
PMTU, EXIT combinations and fw4 transitions, real VPN clients, shared host
netfilter/nDPI, ubus/procd/DoH, firmware/build and remote deploy, cryptographic
and key lifecycle, SSH/counters/Docker/Grafana, watchdog timing and link speed.
Neither static review nor 119/119 schema coverage establishes these results.
