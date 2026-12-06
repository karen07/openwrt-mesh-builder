# Linux EXIT deployment and ownership

Required: shared Ubuntu VPS, no reboot, no replacement of unrelated firewall,
SSH keys, files or network configuration. One normal deploy command, no
separate prepare action. Python 3, root SSH/SCP, iproute2, systemd >=248 and
already active/enabled systemd-networkd; do not enable networkd automatically.
No fixed Ubuntu release. Kernel/module compatibility must be checked on host.

`deploy_servers.py` selects EXIT names, `auto` prefers public for deploy and
undeploy. Check environment, append own SSH keys without removing foreign
ones, prove key-only access before uploading decrypted config to unique
root-only staging. `tools/server_deploy_guard.py` checks ownership, symlinks,
interfaces/type, overlapping LAN/Access/overlay routes, UDP sockets and
explicit UDP DNAT/REDIRECT in iptables, chains/ipsets, networkd collisions.
Conservative snapshot, not proof against future or all policy-routing/nftables
conflicts. `--check` preflights and checks dependencies, removes staging,
does not install keys/packages/configs. Independent SSH required for undeploy;
recommended for cutover, especially reverse-only. Never retry activation
on another endpoint after submission with uncertain result.

Preparation: synchronous SSH output, lock, only missing/incompatible
requirements handled without stopping mesh. `root/prepare-server.sh` uses
`etc/openwrt-mesh/packages.txt`, `versions.env`, reuses installed AWG/module
and cidr-squash; incomplete AWG or incompatible xt_ndpi requires manual
resolution. No automatic AWG upgrade/unload. APT `NEEDRESTART_MODE=l`;
package hooks remain system-wide. Temporary build directory unique, do not
remove foreign checkouts. DKMS only in prepare; staging script not installed.

Apply: independent transient systemd unit under lock, repeat preflight and
runtime checks before stopping owned workers/timers/network with old env.
Remove stale owned paths/sets, copy new artifacts, write
`/etc/owmb-managed-files.json`, activate `owmb-mesh.target`; no apt/build or
reboot in apply. Client polls result and journal, shows SSH errors, verifies
mandatory services; failed individual AWG unit warns. No auto rollback;
failed activation may leave mesh down. If SSH lost, transient unit continues;
inspect `journalctl -u owmb-stage-...` before retry. `root/deploy.sh` activates.

Runtime: `generate_server_runtime.py#build_server_network_files` emits
`00-owmb-*` networkd files for dummy `awg-node`, IPIP `ipip-exit` and unmanaged
AWG matching. Install networkd config 0644 (networkd reads as non-root), AWG
private material 0600. `networkctl reload` may also apply pending foreign
changes. `ActivationPolicy=manual`: install firewall and NAT before bringing
interfaces up; local sysctl enables IPv4 forwarding. AWG via awg-quick, not
networkd; target Wants individual AWG units, requires network/firewall.
Babel foreground with restart on failure; AWG partial failure must not block
Babel. Timers attached to target. Existing iperf3.service not managed; operator
may enable listener separately. Legacy owned batch files recognized/removed
by migration; explicit ip deletion of own netdevs on removal. See [firewall](firewall.md).

Undeploy: stop/remove only owned resources identified in manifest; do not
remove entire shared `/etc/amnezia/amneziawg`. Key ownership ledger
`/etc/owmb-managed-keys.json` records only keys actually appended; remove
only those, preserve legacy unknown and foreign keys. A failed first prepare
can leave ledger keys removable with undeploy. Preserve packages/modules,
forwarding, traffic history; no reboot. Legacy migration recognizes matching
SERVER_NAME and owned script signature, not arbitrary preexisting paths.

Acceptance: check fresh and shared host, repeat apply, collision refusal
before downtime, key-only SSH and foreign authorized_keys, reboot recovery,
partial AWG failure, undeploy with independent SSH. Check actual DKMS,
networkd permissions, netfilter and Docker interactions. Static source and
schema checks do not prove these; no live deployment in this release review.

## Transaction boundaries and recovery (observed)

`deploy_servers.py#bootstrap` sends only public SSH keys and the helper via
interactive SSH stdin, then `run_ssh(..., "true")` verifies BatchMode access.
`ConnectionFailed` (initial SSH return 255) permits trying a fallback alias;
other deploy/submission errors do not. `deploy_one_to_host` uses one temporary
local stage and one remote stage, checks dependencies synchronously, then
submits activation. `--check` uploads a stage too (not a strictly read-only
filesystem operation); removes it after preflight/dependency check and does
not install managed configuration or dependencies.

`server_deploy_guard.py#check_networkd` conservatively rejects earlier foreign
`.network` files, conflicting `.netdev` names and foreign drop-ins; networkd
first-match rules are not interpreted heuristically. `check` checks the
planned file paths, systemd fragments/drop-ins, interface types, all-table IPv4
routes, UDP sockets and port collisions. Existing unrelated default route is
not a conflict. The check is a point-in-time snapshot. Preparation and apply
use nonblocking exclusive `/run/owmb-deploy.lock` separately; apply repeats
preflight and dependency verification before any old service is stopped.

`stop_mesh` stops owned units, runs network-down with old environment, removes
owned netdev definitions before reload/deletion, verifies old links and chains
gone. `apply` destroys obsolete sets only, removes obsolete owned paths,
installs files with AWG 0600 / networkd 0644, writes ownership manifest before
activation (safe retry bookkeeping, not rollback). If activation fails, no
automatic restoration of prior config. Mandatory network/Babel/target must
be active; individual AWG failure is a warning.

`submit_stage` runs apply as Type=oneshot with TimeoutStartSec=45min; local
monotonic 2700 s deadline, polls result/ActiveState/Job every 5 s, reports SSH
errors and reads journal. Lost SSH or absent result is uncertain, not proof
of failure or permission to submit on another host. Undeploy uses `--wait --pipe` to receive completion on the existing connection even after key
removal. Preserve independent management access for destructive operations.

Diagnose failed deploy by stage and actual target: preflight/prepare must not
stop old mesh, activation failure needs journal, `networkctl status` and file
permissions, then mandatory units, actual links, routes and firewall. Never
retry blindly or treat active target as proof of all AWG handshakes.
