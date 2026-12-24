# EXIT accounting, history and visualization

## Scope and invariants

Required: count accepted IPv4 client traffic traversing EXIT, by IP and
client upload/download direction; aggregate by /24, EXIT and time on host.
No router agent, additional EXIT port, payload inspection for accounting or
mandatory host collector service; the optional host units below are not
required for forwarding or history retention. DIRECT and ordinary internal
mesh traffic are invisible. No logs, live link-state or BitTorrent block-count
series yet. WAN counters include foreign traffic; active IP means packets in
interval, not presence or reachability. Store data on EXIT during collector
absence.

## Producer: netfilter and counter sets

`generate_server_runtime.py#traffic_ranges` derives each /16 from exact
LAN+Access union in config_exit_model; no assumed 192.168/16. Two bitmap:ip
sets per range (mesh_tx_A_B, mesh_rx_A_B), packet/byte counters by client IP.
TX before SNAT and after guard, RX established reply after reverse NAT;
see [firewall](firewall.md). Counters include IP headers, not Ethernet or
AWG/IPIP overhead. /16 set storage does not widen allowed client subnets.

`templates/server/etc/traffic-monitor.sh#prepare` clears ready, creates new
sets in temporary names, populates entire bitmap, then renames; never re-add
live entries (may reset counters). `ready` under /run/mesh-traffic gates
sampling; `epoch` is recorded in each frame and `ranges` is compared only by
`prepare`. Epoch changes if ready absent, sets created or ranges change.
Network-down removes ready; repeat deploy can begin a new epoch even when
counter values survive. Accounting failure must not stop forwarding;
filter can omit accounting and sampling skips without ready.

`mesh-traffic.service` is a oneshot with `TimeoutStartSec=45` and
`PartOf`/`Requisite`/`After=owmb-mesh.target`; `mesh-traffic.timer` runs it
minutely with `AccuracySec=1s`, is `PartOf=owmb-mesh.target` and enabled for
`timers.target`. Sampling therefore stops with the target and is cut at 45 s; a
cut sample can leave its `.sample.XXXXXX` directory, because the EXIT trap is
not guaranteed to run on signal termination and retention deletes only
`*.tsv.gz`.

`traffic-monitor.sh` runs with `set -eu`, sources `/etc/awg-server.env` and
sets `umask 077`. `prepare` returns 1 when `TRAFFIC_RANGES` is empty; `sample`
aborts through `${ROUTE_PROBE_IP:?}` when that variable is unset or empty;
`history` fails the whole response on the first unreadable file and exits 2 for
a non-numeric argument; an unknown subcommand exits 2.

## Snapshot and history protocol (observed)

mesh-traffic.timer OnCalendar=minutely, AccuracySec=1s, oneshot sample.
Apply requires the timer to be active (see [deployment](server-deployment.md));
this does not certify individual snapshot success.
`sample` purges history \*.tsv.gz older than 10080 minutes by mtime, obtains
shared /run/awg-server.lock with 2 s timeout, skips if busy or not ready.
Uses date +%s for timestamp/filename, boot_id and epoch. Scan full bitmap via
ipset save; persist nonzero counters only. Metrics: CPU total/idle/softirq
(proc/stat; idle includes iowait), RAM total/available bytes, conntrack
count/max if present, WAN RX/TX bytes/packets/drops/errors via route probe
and sysfs, uptime_seconds. No payload or destination addresses.

Frame is tab-separated records: S timestamp boot epoch; T IP direction
bytes packets; M metric integer value; E end. Direction tx/rx from client
perspective. gzip in temporary same-directory location then rename to
/var/lib/mesh-traffic/<timestamp>.tsv.gz, root-readable history. Sampling
does not reset counters. `history <since>` emits complete files strictly
newer than integer cursor, no destructive read. Concurrent retention cleanup
can fail a response; retry later. Equal timestamps can replace file; clock
rollback can skip samples, no independent monotonic cursor. Reboot/epoch
protect rate computation, not recovery of older skipped frames.

## Consumer: SSH and SQLite

`collect_traffic.py#main`: default config.json and
`$OWMB_STATE_DIR/traffic/traffic.sqlite` (`~/.local/share/owmb` unless
`OWMB_STATE_DIR` or `--db` is set; `tools/default.py#STATE_DIR`), --servers
omitted selects all; nonempty comma/space list selects configured names
case-insensitively. --server-ssh-mode auto|node|public, --db.
Each cycle reads max(ts) per EXIT (0 if none), up to 8 concurrent SSH pulls
of existing gzip files, with serial SQLite imports as downloads finish.
The collector selects files newer than the cursor in one remote shell command,
reports their total compressed byte count, then cats the same list. No server
redeploy is needed; the server's TSV history command remains a manual diagnostic.
SSH connect timeout 10 s, keepalive 15 s x 3; 60 s without new stdout bytes
fails that attempt, no total transfer deadline. Node/public fallback restarts
the missing batch and reports each failure. Require successful SSH exit and exact
byte count before importing. Temporary files are private and removed on exit;
gzip CRC, UTF-8 and frame validation occur in the existing single transaction.
TTY status shows per-EXIT byte progress, rate and ETA; non-TTY periodic logs.
One-shot returns 1 for any handled failure; watch sleeps 60 s after each cycle.
Acceptance: unchanged schema and cursor, no new server packages or runtime changes;
slow progressing transfers finish, stalled ones fail/fallback, invalid/truncated
responses never advance the cursor, empty history succeeds, Ctrl-C cleans up.
Optional local user services; no destructive synchronization between
collectors.

`tools/traffic.py#snapshots` validates S/T/M/E framing, positive timestamp,
boot/epoch, IPv4, tx/rx, nonnegative counters; incomplete frame rejected.
`import_history` inserts whole response in one transaction. Duplicate sample
(exit,ts) ignored, not corrected; duplicate new counter/metric PK or malformed
later frame rolls back earlier new frames. No raw-table FK; importer maintains
correspondence. Schema samples/counters/metrics with intervals, traffic_rates,
metric_rates, active_ips, host_health views. The /24 subnet is computed from
each client IP with a fixed /24 prefix literal in `snapshots`. Snapshot is not
an interval measurement.

`traffic_rates`: same EXIT, adjacent ordered snapshots, same boot and epoch,
positive seconds and nonnegative differences. Prior absent counter means
zero; missing current rows not materialized. First snapshot baseline; missing
samples not zero, reset interval volume unknown. bps=8\*bytes/seconds,
pps=packets/seconds. `metric_rates` CPU/WAN counters require same boot (not
epoch), nonnegative delta; RAM/conntrack gauges. `host_health` uses rate ratios
for CPU/softirq and gauge ratios for RAM/conntrack, WAN bytes converted to bps.
Do not equate WAN RX/TX with client RX/TX or sum unsynchronized rates blindly.

The collector sets `os.umask(0o077)` before creating the database directory and
file. The history size header must be digits within 20 bytes, a body larger
than the announced size aborts the attempt, and an incomplete transfer is
rejected; failure text carries up to 4 KiB of SSH stderr. Progress renders every
0.5 s on a TTY and every 10 s otherwise, with failures on stderr. `CONFIG_PATH`
is working-directory relative, so the collector must run from the repository
root; the optional unit sets `WorkingDirectory`. An unknown `--servers` name is
fatal.

## Display names for addresses

`ip_names(ip, label, kind)` and `subnet_names(subnet, label, kind)` are host
tables created by `open_db` with IF NOT EXISTS. `collect_traffic.py` reloads
config.json and calls `tools/traffic_names.py#refresh_names` each cycle, so a
config edit and an EXIT list change take effect on the next cycle; the tables
are rewritten only when their rows change. Labels: router LAN subnet -> router
name; router LAN gateway -> `<name> (router)`; Access group subnet ->
`<router>: <group>`; Access user -> `<user>` (kind access); DHCP host -> its
name. `kind` is lan, access or router. Unknown addresses keep their IP/CIDR.
Dashboards LEFT JOIN the tables and show a name column beside the raw IP/CIDR
column; device tables also show the Subnet name; the raw column keeps the data link. The subnet and ip variables return
`__text` and `__value` columns, so the picker shows names while filters keep
raw values.

`traffic_names.py#name_rows` assigns router gateway, Access user and DHCP host
labels into one map, so a later DHCP host overrides an earlier Access user or
router gateway label for the same IP.

## Import edge cases and schema evolution

`tools/traffic.py#snapshots` accepts an empty response as zero new frames.
S/E framing must be complete; malformed lines abort even for an already
stored timestamp because parsing precedes INSERT OR IGNORE. A syntactically
valid duplicate timestamp does skip subsequent row insertion/PK checks.
Metrics accept an arbitrary metric name and integer value (including negative
values); unlike traffic counters, the parser does not enforce nonnegative
metrics or a metric allowlist. It does not verify EXIT membership or client
subnet membership; collector/model and trusted SSH producer supply that context.
Integer conversion and SQLite integer range remain input boundaries.

`open_db` creates tables and views IF NOT EXISTS; it does not replace an
existing view definition or implement migrations. When changing a view, plan
how an existing DB receives the change without losing history. `intervals`
uses lag partitioned by exit, ordered by ts; no expected fixed sample period.
`active_ips` counts distinct IPs with positive packet deltas, per EXIT/ts/subnet.
`host_health` uses NULLIF denominators, so absent or zero divisor yields NULL
rather than fabricated zero utilization. First gauges may appear even when
rate metrics have no predecessor. Counter reset exclusion applies per row;
there is no blanket deletion of the entire interval when one counter resets.

## Grafana deployment and access

Required: Grafana is the supported reporting interface; no standalone CSV
reporting CLI. Collection and SQLite storage remain independent of Grafana.

`grafana/start.sh [start|stop|status|logs]`: standard rootful Docker Compose V2,
non-root owner, dynamic OWMB_UID/GID, creates DB if absent with restrictive
umask, checks read/write permissions. Compose restart unless-stopped. State
lives in `$OWMB_STATE_DIR` (`~/.local/share/owmb` by default, absolute paths
only): `traffic/traffic.sqlite` and `grafana-data/` are created there, never
in the repository.
`grafana/compose.yaml`: image grafana/grafana:13.3.0, SQLite plugin
frser-sqlite-datasource@4.0.6, override OWMB_GRAFANA_IMAGE, BIND/PORT via
OWMB_GRAFANA_BIND and OWMB_GRAFANA_PORT. Default 0.0.0.0:3000 with anonymous
Viewer access: anyone reaching the port reads dashboards without a login and
cannot edit. The admin account keeps its password (admin/admin by default;
change it) and is only needed for administration. Keep on trusted network. No
automatic firewall changes. Sign-up disabled. One Compose project per host; rootless/userns
not verified. `$OWMB_STATE_DIR/traffic` read-only mount,
`$OWMB_STATE_DIR/grafana-data` persistent settings,
no SSH credentials or config.json. Datasource mode=ro without immutable=1;
rollback journal, not WAL. The repository keeps only compose, provisioning
and dashboards; state directories are outside it and not part of generated
node output. Use `grafana/start.sh` from the project root;
it changes into that root before invoking Compose. Dashboards provisioned from JSON/YAML:
Overview (9), EXIT Details (16), Device Traffic (10), 6 h default, 1 min refresh.
Two compatible samples needed for rates; refresh page for new variable values.
Table data links: EXIT rows open EXIT Details for that server. Top subnets
and Top devices in Overview/EXIT Details open Device Traffic with the clicked
subnet/IP, selected EXITs (queryparam format supports multi/All), and absolute
time bounds. Subnet links set IP=All; device links from Overview/EXIT Details
set subnet=All. Selected devices in Device Traffic preserve EXIT and subnet
selection while selecting the clicked IP. Device Traffic repeats Top devices
by speed and Top subnets by speed across the selected EXITs below the
bandwidth graph: top 20 by peak download rate within the selected range and
the EXIT/subnet/IP
filters, where peak is the highest interval rate and Avg divides rx bytes by
the seconds of the intervals with traffic; device links keep subnet
selection, subnet links set IP=All. Header links keep time but reset
filters. Overview count stats use zero decimal places. No SQL/schema changes.

The provisioned provider is `OpenWrt Mesh` in folder `OpenWrt Mesh` with
`disableDeletion: false`, `allowUiUpdates: false` and
`updateIntervalSeconds: 60`, so UI edits to provisioned dashboards are not
persisted. The datasource `Mesh Traffic` is `access: proxy`, `isDefault: true`,
`editable: false` and reads `/mesh/traffic.sqlite` with `mode=ro` and
`attachLimit: 0`; the home dashboard is
`/mesh-dashboards/01-mesh-overview.json`. All three dashboards are
`editable: false` with browser timezone; the Overview and Device Traffic `exit`
variables are multi-select with All, while EXIT Details uses a single-select
`exit` without All.

## Optional host services

`scripts/install_monitoring_services.py` writes two systemd user units into
`${XDG_CONFIG_HOME:-~/.config}/systemd/user/` with absolute repository and
interpreter paths: `owmb-collector.service` runs `collect_traffic.py --watch`
from the repository root; `owmb-grafana.service` is a oneshot with
`RemainAfterExit=yes` running `grafana/start.sh start` and `stop`. Both use
`Restart=on-failure`, `RestartSec=30s` and a start limit of 5 per 300 s; the
collector uses `KillSignal=SIGINT` so stopping runs the Ctrl-C cleanup path.
The script refuses to replace a differing existing unit file without
`--force`, then runs daemon-reload and enable --now for the collector and
Grafana in that order. It requires a reachable systemd user manager; without
linger the units start at first login, not at boot. A failed Grafana start
leaves the enabled collector in place. Removal is manual: disable --now,
delete both unit files, daemon-reload. `grafana/start.sh` itself neither
installs nor starts the collector.

`install_monitoring_services.py` quotes `ExecStart` paths with `%` doubled and
refuses a repository path with leading or trailing whitespace or non-printable
characters; an unreadable or non-UTF-8 unit counts as differing; the user
manager must report `running`, `degraded` or `starting`; both units are
`WantedBy=default.target` with `Restart=on-failure` and `RestartSec=30s`.

## Producer failure and dashboard query correspondence (observed)

`traffic-monitor.sh#prepare` checks existing set names, not their full type,
range, flags or membership. Partial creation returns failure with ready absent;
failed add/rename attempts staging cleanup. A later prepare can reuse already
created sets, but epoch is refreshed on missing ready/new sets/range change.
`sample` uses set -eu, shared lock and ready gate, private temp dir with EXIT
cleanup. A failed ipset save/gzip/mv prevents final frame publication; retention
runs before locking. There is no all-counter atomic snapshot across sets.
Optional unreadable conntrack/WAN files are omitted. Route-probe pipeline has
no pipefail; absent WAN dev can omit WAN metrics without aborting the frame.
Timestamp filenames use wall time, so clock rollback and repeat second are
not recoverable through max(ts) cursor. History streams glob order, accepts
nonnegative digit-only cursor (invalid -> 2); absent or empty argument defaults
to 0. Missing files return empty.
The collector's remote listing and transfer share the same fixed file list.
Retention or replacement during the read can fail the byte-count/SSH checks;
there is no history lock or resume within a batch. Failed imports roll back;
next invocation/watch cycle retries from the committed cursor. No attempt is
made to recover files already deleted by retention. Ctrl-C cancels SSH workers.
No automatic pruning of host SQLite; seven-day retention is EXIT history only.

All three dashboard JSONs use datasource uid owmb-mesh-sqlite, interpolated
sqlstring EXIT filters and epoch seconds from Grafana milliseconds /1000.
Volume/top/peak panels exclude intervals whose start is outside the chosen
range; no partial-boundary prorating. Bandwidth/packet-rate time series select
interval endpoints, join per-EXIT interval validity to traffic_rates sums,
and show zero for missing matching rows in valid intervals, NULL for invalid
boot/epoch intervals. This can hide a per-counter reset as zero if no other
valid rows, not evidence of zero actual packets. Overview sample status uses
all stored samples for selected EXITs, independent of dashboard time window;
its columns are exit, First sample UTC, Last sample UTC, Age and Samples.
Device filters chain EXIT -> subnet -> IP from counters; averages divide
selected bytes by total valid observed duration per EXIT (including idle),
peak is maximum per-EXIT interval aggregate, not simultaneous network-wide peak.
EXIT Details uses host_health/metric_rates for resource and WAN telemetry;
CPU/RAM/conntrack are not client-only accounting. `grafana/start.sh` works from
script dir, refuses root for start, creates `$OWMB_STATE_DIR/traffic` and
`$OWMB_STATE_DIR/grafana-data`, uses
matching UID/GID and read-only SQLite mount with attachLimit=0. stop/status/logs
operate the same Compose project; it does not start the collector. Grafana user
permissions/SQL interpolation/plugin runtime require separate execution tests.

## Acceptance and failure diagnosis

Trace exact network union -> firewall order -> bitmap -> sample -> history
-> cursor/import -> views -> dashboard variables. Test both directions for
LAN and Access, resets/redeploy, duplicate and incomplete response, retention,
clock rollback, missing samples, accounting failure, independent collectors.
If graph empty check history, cursor, epochs, SQL views, datasource read
permissions and filters; freshness not proof of Internet availability.
Offline SQLite and mock tests in COVERAGE are not real netfilter, SSH or
Docker/Grafana verification. No live execution in this documentation rewrite.
