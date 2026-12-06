# Operations, watchdog, logs and topology measurements

`run_routers.py`, `run_servers.py`, `remote_exec.py`, `remote_hosts.py`,
`targets.py`, `cli_common.py`, `router_order.py` provide SSH execution and
selection. Empty selection means all configured nodes; names case insensitive,
unknown names rejected, comma/space lists deduplicated. Server SSH mode
`auto|node|public`; deploy/undeploy prefer public in auto (see deployment).
Version outputs, remote command results, UCI, routes and logs are different
evidence; do not infer reachability from intended configuration.

`collect_link_speeds.py#build_measurement_tasks`, `#collect_speeds_async`,
`#collect_source_speeds` measure directional links via iperf3, not available
capacity or Babel costs. Avoid concurrent measurements sharing endpoint;
`--jobs` positive, default about half topology nodes. `--topology-source`
`generated|config`; `--format table|tsv|json`, time/bitrate and progress options.
Output model in `link_speed_model.py`; `topology_data.py`, `topology_metrics.py`
feed `render_topology_2d.py`, `render_topology_3d.py`, HTML and SVG templates.
Planned graph differs from generated graph, neither proves a live link.
2D SVG and HTML share geometry; closing spine ring edge outside Spine/EXIT
rows; two-node ring one straight edge. Geometry has no routing effect.
No background router log collector, automated link-state monitoring or
bandwidth-based routing in this release.

`ping-reboot.sh` separately monitors configured hosts; initial continuous
reachability arms watchdog, loss must persist after arming before reboot.
Default hosts 195.208.4.1 and 77.88.8.8; any response succeeds. Defaults:
5 consecutive successes arm, 5 consecutive failures after arming reboot,
10 s interval, 2 s ping timeout. Success resets failures; failed warmup
resets successes. Unarmed hard fallback after 3600 s since start (0 disables).
Uses `/proc/uptime` monotonic time, not wall clock. `once` checks without
reboot; `run` is procd loop. Do not reboot after a single lost ping; reboot
is coarse recovery, not Babel or EXIT selection.
`dns-failover.sh` recovery is independent; see [dns](dns.md).
OpenWrt procd services under `routers/example/files/etc/init.d/`; iperf3-server
registers `iperf3 -s`, registration not proof listener works. Linux systemd
units under server template plus generated units. Do not add a separate
monitoring daemon on routers or local collector unit without requirement.

Logs: standard logger tags and daemon.notice/warning/err/crit, optional
LOG_DEBUG=1 where supported. No separate history or extra network probes
for logging; repeated failures may log every retry, normal unchanged cycles
quiet. `logread -e exit-route`, `dns-failover`, `ping-reboot`, `update-ipsets`,
`iperf3-server`. EXIT `journalctl -t awg-server`, `-t update-ipsets`,
`-u awg-server-network.service`, `-u owmb-babeld.service`,
`-u exit-direct-guard.service`. A successful reload or signal does not prove
kernel/data plane or service recovery. `exit-route.sh status` shows UCI ACTIVE,
APPLY and HOP first hop (see [exit](exit.md)); use `ip route`, actual nft rules,
AWG handshakes, service status and end-to-end tests independently.

Acceptance: verify negative/positive SSH paths, endpoint-disjoint scheduling,
plan/generated/measured visualization inputs, watchdog arming/recovery and
logs. Real network timing and speed are not verified by static checks.

## SSH, measurement and recovery contracts (observed)

`targets.py#select_config_names` selects all only for an empty values list;
comma/space tokens are normalized case-insensitively, duplicate names ignored
and unknown names fail. A list containing an empty string is different from
an empty list. `remote_hosts.py#server_ssh_hosts` orders node then public in
auto; deployment reverses the order for cutover. `remote_exec.py#run_ssh` uses
BatchMode, selected generated SSH config if it exists, connect timeout and
outer command timeout with grace. `run_captured_remote` retries next alias on
any nonzero return, not just connection failure. This suits read-only history
but arbitrary operator commands may already have side effects before retry.
The deployment-specific path deliberately avoids uncertain activation replay.

`collect_link_speeds.py#default_jobs` takes half the count of distinct endpoints
(minimum one). `pop_schedulable_task` requires endpoint disjointness; this
avoids local endpoint contention, not contention on shared intermediate WAN
or mesh paths. `build_iperf_command` checks remote iperf3 and jq, runs each
unique target with 1 s connection timeout, JSON parsing chooses received,
then sent, then sum bps. Status distinguishes missing tools, iperf failure,
zero throughput and positive throughput. These measurements do not measure
packet loss, latency or available bandwidth with a guaranteed accuracy;
route selection remains independent. Preserve directional results and error
status rather than treating every zero as a proven link outage.

Troubleshoot a missing link by comparing expected/generated graph, actual
interface addresses/handshakes, Babel neighbor/routes and then iperf. A down
measurement is not sufficient to trigger reboot, key rotation or rerouting.
The watchdog uses separate external ping evidence; no central failure detector.
