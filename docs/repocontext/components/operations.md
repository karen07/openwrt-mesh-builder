# Management, recovery and link measurements

## Management command contract

Operator entrypoints live in `scripts/`; invoke from the project root.
Paths in `tools/default.py` resolve relative to the working directory, except
`STATE_DIR`/`TRAFFIC_DB_PATH`, the host state outside the repository
(`~/.local/share/owmb` by default, `OWMB_STATE_DIR` override).

`run_routers.py` defaults to OpenWrt version, executes all routers in leaf,
mesh hub, main_router order. `run_servers.py` defaults to /etc/deploy_version,
accepts --servers list. Commands run on selected SSH aliases, not a runtime
controller. `targets.py#select_config_names` selects all only if values list
empty; comma/space tokens normalized case-insensitively, duplicate ignored,
unknown rejected. Values containing only empty strings/separators select
none. Omitted `collect_traffic.py --servers` passes [] correctly.
`remote_hosts.py#server_ssh_hosts` orders node then public in auto; deployment
reverses that preference. `remote_exec.py#run_ssh` uses BatchMode, generated
SSH config if present, connect timeout and outer timeout with grace.
`run_captured_remote` retries next alias on any nonzero result, including
remote command failure. Arbitrary command may already have side effects;
history is safe read-only retry, deployment has a separate submission path.
See [materials](materials.md) and [server-deployment](server-deployment.md).

`run_routers.py` and `run_servers.py` accept `--ssh-timeout`; `run_servers.py`
and `collect_link_speeds.py` accept `--server-ssh-mode auto|node|public`.
`run_servers.py` aborts with "no exit_hubs defined in config" when the
selection resolves to an empty list. `cli_common.py#parse_csv_names` rejects
empty and case-insensitively duplicate names, returns an empty list for a lone
`all` and rejects `all` mixed with names; `ask_yes_no` accepts `yes`/`y` and
`no`/`n`.

## Link measurement and renderers

`collect_link_speeds.py#build_measurement_tasks` produces directional
iperf3 jobs from generated AWG/UCI (default) or config graph. `--list-targets`
prints plan without measurements; --topology-source generated|config.
--jobs positive, default max(1, distinct endpoints // 2). Async scheduler
`pop_schedulable_task` requires endpoint disjointness; this limits endpoint
contention, not shared path contention. `build_iperf_command` checks iperf3
and jq, uses 1 s connect timeout; JSON selects received, then sent, then sum
bps. Default --iperf-time 1 s, --iperf-bitrate empty. Positive throughput,
zero, missing tools and failures have distinct status. --format table|tsv|json,
--out, --json-out, --progress/--no-progress, --verbose supported. Report text
and JSON under link-speeds/ by default. These are measured directional speeds,
not guaranteed available capacity, latency/loss or routing weights.

`link_speed_model.py` defines result model; `topology_data.py`,
`topology_metrics.py`, `topology_index.py` feed render_topology_2d.py and
render_topology_3d.py. 2D HTML Canvas and static SVG share layout geometry;
spine ring closing edge outside Spine/EXIT rows, two-node ring straight edge.
3D aligns node/edge identity. Direction modes from/to/topology, link group
and speed filtering; missing/failed/down not speed scale. --topology-only
with --topology-source config|generated does not need measurements.
--speeds-json, --title, --out, 2D --svg-out and --only all|topology|from|to;
3D --three-url and --orbit-url. Outputs topology/topology-2d.html,
topology-2d.svg and topology-3d.html. Rendering cannot change routing.
No live topology monitor or bandwidth-aware Babel in current release.

`collect_link_speeds.py` rejects a non-positive `--iperf-time`, writes its text
and JSON outputs through `file_ops.write_text_output` (parent directories
created, in-place overwrite, not atomic) and defaults to the configured
link-speeds text and JSON paths. A `LinkSpeedRow` carries `source_kind`,
`source`, `source_ssh`, `link_type`, `peer_kind`, `peer`, `iface`, `peer_ip`,
`mbps` and `status`; the table prints `kind:name` cells and one decimal for
`mbps`. When a command timeout is supplied it replaces the SSH connect timeout,
and the process timeout derives from the same value.

## Renderer input identity and metric selection

`topology_metrics.py#SpeedIndex` indexes by (link_type, source_kind:name,
peer_kind:name), not just the unqualified node name. Duplicate directions
choose highest metric_rank: positive up (3), down (2), recognized failures
(1), other/target (0), then largest Mbit/s; equal rank keeps the first row.
Recognized failures are `iperf-fail`, `ssh-fail`, `missing` and `jq-missing`;
the collector's `iperf-missing` is not recognized and ranks with other/target.
The two directions are independent, not averaged. PairMetric.best_mbps takes
max of present metrics regardless of status, while min_up_mbps filters up
positive metrics and returns 0 if none. Consumers must distinguish missing,
planned and measured edges. `load_speed_rows` requires a JSON object with
rows list, skips non-object items, coerces missing text to empty and invalid
float values to 0; it is not strict schema validation. Missing/invalid JSON
aborts. Timestamp conversion is local-time formatting. `topology_data.py`
constructs roles from config (spine vs leaf, public EXIT in AUTO ring order,
reverse EXIT after public); generated index checks actual AWG aliases, and
planned rows have status target, 0 Mbps, peer_ip configured. A planned graph
must not be interpreted as measured availability. Renderers are read-only
consumers; changes to oriented link aliases require updating collection and
visualization together.

## Local watchdog and service recovery

`templates/router/files/etc/scripts/ping-reboot.sh` is independent of Babel,
EXIT and DNS. Defaults hosts 195.208.4.1 and 77.88.8.8 (any success), 10 s
pause, 2 s ping timeout. Five consecutive successes arm fast recovery;
failed warmup resets success streak. Once armed, five consecutive failures
trigger reboot; success clears failure streak. Hard unarmed fallback after
3600 s since start (0 disables). Uses /proc/uptime, not wall time. once
probes without reboot, run is procd loop. Do not equate an iperf failure with
watchdog evidence. Coarse reboot cannot resolve provider outage. DoH recovery
is separately defined in [dns](dns.md). iperf3-server procd registers iperf3 -s;
registration not proof listener works. Linux deployment attempts to enable
the stock iperf3 service when no listener exists; see [deployment](server-deployment.md)
for shared-host ownership and warning semantics.

`ping-reboot.sh` reads `host` as a list plus `arm_successes`, `unarmed_reboot`,
`interval`, `max_failures` and `timeout` from UCI section `main`, with defaults
5, 3600, 10, 5 and 2; an empty host list logs "no ping hosts configured" and
exits 1. `once` exits 0 when connectivity is OK and 1 when all hosts are
unreachable; `run` traps TERM/INT, logs "service stopped" and exits 0; any
other argument prints usage and exits 2. A reboot request runs `sync`, then
`reboot || log_err ...` and exits 0, so a failed reboot ends the loop
successfully. `init.d/ping-reboot` and `init.d/iperf3-server` both use
`USE_PROCD=1` with `START=99` and no respawn parameters; the iperf3 instance
runs `/usr/bin/iperf3 -s` with stdout and stderr to logd and no bind address or
port.

## Remote execution, scheduling and visualization boundaries (observed)

`remote_exec.py` resolves generated SSH config or uses default SSH lookup.
Captured ssh uses BatchMode and subprocess timeout (connect timeout plus grace);
scp uses -O and a separate timeout. Interactive bootstrap/deploy uses
ConnectionAttempts=1 without BatchMode, not the captured-command fallback.
An empty alias tuple raises; failed attempts retain only last result; successful
fallback identifies alternate alias. A timeout does not establish that the
remote command stopped. `run_routers.py` and `run_servers.py` run sequentially,
continue after handled host failures and aggregate exit status.
`cli_common.py#command_from_argv` joins command arguments with spaces rather
than preserving original shell quoting; quote complete remote commands.
Captured process exceptions map to rc=1; checked process failures abort. These tools
must not be treated as exactly-once execution. See deployment for uncertain
submission and independent removal. `upgrade_routers.py` owns firmware flow.

`collect_link_speeds.py#collect_speeds_async` scans pending work for first task
with neither endpoint busy, reserves both, uses asyncio FIRST_COMPLETED,
releases both and extends results. Jobs limit capped at task count; an empty
plan returns no rows; pending with no runnable/active task raises scheduler
stall. Endpoints keyed by node kind and name. Each direction is separate and
can contend on shared physical paths. Remote command sorts/uniques label/IP,
uses TCP iperf3 -J, picks received/sent/sum bps, emits iperf-missing, jq-missing,
iperf-fail, down or up. Budget max(ssh_timeout, targets\*max(iperf_time+2,3)
+ssh_timeout+5). Failed SSH returns ssh-fail rows for requested targets;
unknown/malformed output skipped, invalid bps coerced to zero, absent requested
row becomes missing; a supplied remote status is retained independently of bps.
Convert bps/1e6. Final sorting stabilizes report order; no aggregate failure
exit solely because links report down. --list-targets skips measurement and
default output-file creation; explicit output paths still honored. Generated
index detects AWG interface names and server conf stems, not live link state;
missing generated paths warn, no generated rows fails with guidance to generate
or use config mode. Config-only topology is planned evidence.

`render_topology_2d.py#measured_roles` and `topology_3d_graph.py#graph_nodes`
use config roles if names overlap imported rows, merge additional row nodes,
otherwise infer solely from measurements. Partial name overlap can mix config
and imported nodes; no deployment identity fingerprint in speed JSON. The two
role paths differ for row-only nodes: SVG roles keep config spines and put
unknown exits in the reverse row, while canvas/3D merge row-inferred spines
and put unknown exits in the public-exit layer; without config every measured
exit is drawn as public in canvas/3D. Graph
edge identity is unordered pair plus link type; metrics remain directional.
2D layout (`topology_2d_layout.py`, `topology_svg_geometry.py`) shares SVG/Canvas
paths; public EXITs can appear twice in visual layout; unmeasured expected
edges can have null metrics, not invented speed. 3D uses layer-specific
positions and ring order, not geographic locations. --topology-only requires
config, generated source requires nonempty rows; 2D disallows from/to in this
mode. Measured mode requires nonempty rows. HTML wrappers substitute title
and JSON into templates; title is escaped but JSON is not script-escaped,
so treat external measurement/title inputs as trusted before viewing HTML.
3D additionally imports configurable Three.js/OrbitControls URLs. No live
fetch of link measurements. Direction from/to reverses visual path and metric;
status not up maps to zero for filtering but status colors distinct from speed.
Group selection and range filter affect display only; topology mode ignores
speed, zero-speed failures visible when lower range endpoint is zero; range
endpoints are logarithmic with inclusive open slider extremes. SVG is static
and always topology-colored; --only changes only the HTML initial mode. The
SVG omits non-ring links that have no row in the drawn direction, the canvas
draws them as missing, and 3D has only row-backed edges. HTML offers pointer
hover, zoom/pan (2D), orbit/zoom (3D), no route mutation.
Browser and external JS loading still require runtime verification.

`process.py#run_captured` returns the completed process without mapping
exceptions, so `TimeoutExpired` and `OSError` propagate; `run_interactive` has
no outer timeout; `need` dies on a missing command. `remote_exec.py` requires
`ssh_key_dir` in `config.json` and builds the generated config as
`<ssh_key_dir>/config`; `error_text` falls back to "ssh exited with code N",
and `fallback_used` is true only when more than one alias is configured.
Half-generated links produce a `topology warning:` on stderr and are omitted
without failing the render. `--out` also relocates the SVG to the same stem
with `.svg` unless `--svg-out` is given, and each 2D run overwrites HTML then
SVG. `load_speed_rows` stringifies present non-string values, so JSON null
becomes the text "None", and a non-integer `generated_at` or `iperf_time`
raises an uncaught `ValueError`. The speed scale constants and the colormap
exist both in `default.py`/`topology_svg_colors.py` and in both HTML
templates, so changing the Python constants does not change the HTML pages; the
SVG still uses the Python values. The 3D renderer defaults to pinned
`unpkg.com` three@0.160.0 module URLs
fetched at view time. Without config, spines are inferred from router mesh
out-degree and public exits from `exit`/`exit-exit` rows.

## Observability and acceptance

Standard logger tags with daemon.notice/warning/err/crit, LOG_DEBUG=1 where
supported. No additional probes/history for logging; repeated failures can
log each retry, unchanged success normally quiet. OpenWrt logread tags:
exit-route, dns-failover, ping-reboot, update-ipsets, iperf3-server. Linux
journal tags awg-server/update-ipsets and units awg-server-network.service,
owmb-babeld.service, exit-direct-guard.service, mesh-traffic.service.
Status/reload/signal success is not packet delivery. exit-route status ACTIVE,
APPLY and HOP have limited meaning ([exit](exit.md)). Check actual interfaces,
AWG handshakes, Babel neighbors/routes, kernel nft/iptables, end-to-end traffic.
Do not add central agent, router log collector or local collector unit without
requirement. Test target selection and SSH failure, endpoint-disjoint scheduling,
planned/generated/measured render inputs, watchdog arming and failure, log
visibility. Live timing/speeds, browser rendering and actual remote execution remain
unverified. See [monitoring](monitoring.md) for historical traffic reports.
