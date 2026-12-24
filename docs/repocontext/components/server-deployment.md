# Linux EXIT deployment

## Required boundary

Shared Ubuntu VPS; no reboot, automatic network manager switch, broad firewall
flush, foreign key/file removal or automatic rollback. Single normal deploy
command includes dependency preparation. Root SSH/SCP, Python 3, iproute2,
systemd >=248, networkd active and enabled before deployment. No fixed Ubuntu
release; verify kernel/module compatibility on host. Current manifest-backed
installations only; without a manifest, an existing mesh ENV blocks deployment.
Historical installations must be removed explicitly outside this implementation.
Redeploy and removal must preserve foreign resources and current failure recovery.

## Entry points and state transitions

`deploy_servers.py`: selected server names or all, --check, --undeploy,
--server-ssh-mode auto|node|public, --ssh-connect-timeout
(positive integer, default 5 s; ConnectTimeout for interactive SSH/SCP and for
the BatchMode verify and result-poll ssh calls).
Selected servers execute sequentially; per-server errors are reported and
remaining servers are attempted. Any failed server yields exit status 1.
Auto prefers public over node for deployment/removal. Reverse-only server
needs independent first bootstrap. `bootstrap` sends public keys and helper
via interactive SSH stdin, appends owned keys, then run_ssh("true") verifies
BatchMode before decrypted staging. ConnectionFailed (initial SSH 255) permits
fallback alias; other deploy/submission failures do not. Never resubmit
uncertain activation on another alias. `deploy_one_to_host` uses one local
and remote protected stage, synchronous preflight/prepare then activation.
--check stages temporarily and removes stage after checks; no key/package/
configuration install, not literally filesystem read-only.

`server_deploy_guard.py#check` examines planned files, ownership/symlinks,
interfaces/type, all-table IPv4 routes, UDP sockets, explicit UDP DNAT/REDIRECT,
chains/ipsets, unit fragments/drop-ins, networkd. Default/unrelated route
not conflict; overlapping foreign route rejected. `check_networkd` conservatively
rejects earlier foreign .network files, conflicting .netdev names and drop-ins;
no heuristic first-match interpretation. Point-in-time snapshot, not guarantee
against future changes or all policy-routing/nftables conflicts.

Preparation and apply each hold nonblocking exclusive /run/owmb-deploy.lock.
`prepare` does not stop existing mesh. root/prepare-server.sh uses
etc/openwrt-mesh/packages.txt and versions.env, checks missing/incompatible
requirements, reuses installed suitable AWG and cidr-squash. Incomplete AWG
or incompatible xt_ndpi needs manual resolution; no automatic AWG unload or
upgrade. APT NEEDRESTART_MODE=l; package hooks remain system-wide. Unique
temporary build directories; never delete foreign checkouts. DKMS only in
prepare; staging script not installed.

## Preflight predicates and ownership limits

`server_deploy_guard.py#check_files` accepts only /etc/ and /root/ targets,
rejects .. path components and symlinks in path or ancestors, and rejects
existing non-owned files. The staged tree permits etc/root/helper.py and
requires generated firewall fragments, networkd definitions, dependency
files and AWG systemd drop-ins. prepare-server.sh is a staging-only input.
The staged installable file set and installed manifest must exactly match
the current generated file set; missing or extra entries abort before
mutation. The manifest includes /root/deploy_version even after activation
consumes it. The version output
/etc/deploy_version derives from the manifest-owned /root/deploy_version.
Preflight rejects foreign version files. Existing interface names are accepted
only in the installed owned set with expected kind (dummy, ipip, amneziawg).
The current Babel service uses a PID file; if present it must hold a numeric
PID > 1 and, when that process exists, identify the expected binary and
config. Do not kill by PID alone.

The ownership manifest, the installed ENV and the SSH key ledger must all name
the requested server. When `/boot/config-$(uname -r)` exists, `CONFIG_DUMMY`,
`CONFIG_NET_IPIP` and `CONFIG_IP_SET` must be `=y` or `=m`.

`check_routes` ignores default routes and routes whose every device is old
owned; compares remaining prefixes against client, node/IPIP and tunnel
networks. `check_ports` allows occupied planned UDP ports only when detected
AWG holders are old owned; `check_nat_ports` looks for explicit UDP DNAT/
REDIRECT dport lists or colon ranges, not arbitrary nftables expressions.
Networkd checks lexical name ordering, foreign .netdev Name, masks of
expected .network and .netdev files and drop-in directories; unit fragment
paths and instance drop-ins have separate ownership checks. These conservative checks
can refuse harmless host configurations; do not relax them without explicit
shared-host safety review.

Observed failure boundary: after stop_mesh, copy/install operations may fail
before new ownership manifest is written, so a failed copy can leave files
not recognized on retry. The manifest is written before activation, not
before all writes. Activation failure is better covered by existing ownership
bookkeeping, but no general transactional recovery is implemented.

## Apply and failure recovery

`apply` repeats preflight and dependency verification before downtime.
`stop_mesh` stops owned timers/workers, then stops old
AWG instances sequentially before the target stops Babel and the network service. If a stopped
instance leaves an owned link, retry awg-quick down under the shared AWG lock.
Verify link absence before network-down; failure retains the firewall and
blocks replacement. Remove old managed netdev definitions before reload/
deletion and verify old links/chains gone. Destroy obsolete owned sets and files only. Copy new artifacts,
AWG 0600 and networkd 0644. Write /etc/owmb-managed-files.json before activation
for retry bookkeeping, not rollback. root/deploy.sh activates owmb-mesh.target.
No apt/build/reboot during apply. Mandatory network/Babel/target and both
owned timers active; failed individual AWG unit warning; when configured AWG instances exist, at
least one must be active or apply fails. Empty AWG sets remain valid.

`submit_stage` runs independent Type=oneshot systemd unit TimeoutStartSec=45min.
Client monotonic deadline 2700 s, polls result/ActiveState/Job every 5 s,
reports SSH errors and reads journal. Lost SSH or absent result is uncertain;
unit can continue independently. Failed activation may leave mesh down;
no automatic restoration of prior config. Inspect journalctl -u owmb-stage-...
and actual state before retrying. Do not conflate active target with handshakes.

`deploy.sh#activate` chmods 0755 `/etc/awg-server.sh` and
`/etc/scripts/update-ipsets.sh` when present, requires `/etc/traffic-monitor.sh`
to be chmod-able, then fails on `systemctl daemon-reload`, `networkctl reload`,
`systemctl enable owmb-mesh.target` or `systemctl start owmb-mesh.target`.
`ensure_iperf3` only warns and never fails activation. `update_deploy_version`
returns silently when `/root/deploy_version` is missing or empty, accepts only
`<hex><hex>* YYYY-*` or `unknown YYYY-*`, writes `<PRETTY_NAME|Linux> <version>`
to `/etc/deploy_version` and removes the staged file; its failure fails
activation after the target is already started. `destroy_sets` keeps an owned
ipset that `ipset destroy` refuses as still referenced, prints a warning and
lets apply continue.

## Runtime ownership

`generate_server_runtime.py#build_server_network_files` creates 00-owmb-\*
networkd .netdev/.network for awg-node dummy, ipip-exit IPIP, unmanaged AWG
match. ActivationPolicy=manual so firewall/NAT precedes bringing interfaces
up; local sysctl enables IPv4 forwarding. networkctl reload can apply pending
foreign changes. AWG via awg-quick (not networkd). Each generated instance
drop-in serializes the complete up/down command with the same exclusive
/run/lock/owmb-awg.lock via /usr/bin/flock, independently of the firewall
lock. This mitigates interrupted interface dumps during concurrent own AWG
operations; foreign processes do not participate. Preserve unit dependencies
and upstream failure status. Explicit sequential shutdown is used for deploy
and removal. A failed/inactive unit with a remaining owned link is retried
using its installed config; persistent failures abort. No broad deletion. Accept repeated deploy, stop/start and removal with no
leftover own links; live verification required. Target Wants each AWG,
Requires network/firewall; Babel foreground restart on failure and tolerates
partial AWG failure. Timers attached to target. Activation checks both owned
`exit-direct-guard.timer` and `mesh-traffic.timer` independently; inactive
units fail apply without stopping the already running mesh or rolling back.

Required measurement-service policy (approved deployment change): after the
mesh target starts, `deploy.sh#ensure_iperf3` checks TCP port 5201. Preserve
any existing listener and do not restart an active iperf3.service. If the
port is free and the service inactive, enable and start the installed stock
iperf3.service; recheck the listener. Probe/start/listener failure is a
warning, not a mesh deployment failure. No new unit, ownership manifest
entry, firewall rule or modification of existing iperf3 configuration.
Leave the package service running/enabled on redeploy and removal. A listener
is not proof of iperf protocol or peer reachability; the host firewall and
service bind settings govern WAN exposure. Acceptance: mocked occupied/free
port and failed-service paths, each timer inactive independently; real
systemd and mesh iperf connection tests remain necessary.

Own netdev deletion is explicit. See [firewall](firewall.md)
for packet boundary and [monitoring](monitoring.md) for timer/history.

`awg-server-network.service` is a oneshot with `RemainAfterExit=yes`,
`BindsTo=systemd-networkd.service`, `PartOf=owmb-mesh.target`,
`ExecStart=/etc/awg-server.sh network-up`,
`ExecStopPost=/etc/awg-server.sh network-down`, `TimeoutStartSec=300` and
`TimeoutStopSec=240`.

## Removal and keys

`--undeploy` independent SSH required; --wait --pipe receives completion even
after key removal. Remove only manifest-owned resources, not full
/etc/amnezia/amneziawg. /etc/owmb-managed-keys.json tracks only keys actually
appended; preserve preexisting/unknown/foreign keys. Failed first prepare
can leave ledger keys removable with undeploy. Preserve packages/modules,
forwarding, traffic history; no reboot. No inferred ownership or historical
installation recognition.

`authorize` holds a nonblocking exclusive `/run/owmb-deploy.lock` and runs
`check_environment`, `owned_state(name)`, `owned_keys(name)` and
`check_auth_path()` before appending; it creates `/root/.ssh` (0700) and
`/root/.ssh/authorized_keys` (0600) when absent, appends only keys that are not
already present and records `previous | added` in the ledger.

The staged tree never carries `root/.ssh/authorized_keys`: it is removed before
decryption and marker checks, and `planned()` would reject it as an unexpected
generated file. A failed stage upload attempts remote removal of the partially
uploaded decrypted stage and only warns when that cleanup fails.

## Dependency preparation and partial-state boundaries (observed)

`prepare-server.sh#prepare` installs only missing packages.txt entries and
running-kernel headers via apt-get update/install -y --no-upgrade when needed;
APT can still change dependencies/run hooks. Unique /var/tmp/owmb-build.\*
removed on shell exit. Order: nDPI, AmneziaWG, cidr-squash. Existing nDPI must
load, report configured commit prefix and pass an unattached temporary
AWG_NDPI_TEST\_$$ rule insertion; otherwise refuse to replace any existing
module. Fresh nDPI requires conntrack, labels and connlabel kernel options,
and LIVEPATCH=y on kernels >=5.18. Clone configured branch, checkout exact
commit detached, autogen/configure, build/install modules and extension,
depmod/modprobe and match probe. nDPI is not installed through the AWG DKMS
path. Probe cleanup suppresses flush/delete errors, so failure can leave a
stray test chain. No general package or module rollback.

Existing AWG is reused if both commands are present, modprobe succeeds and
awg --version works; this does not prove a specific feature/version family.
An incomplete install aborts. Fresh AWG selects highest version-sorted tags
matching vX.Y.YYYYMMDD (optional numeric suffix) independently for kernel/tools
and requires matching major.minor families. Exact-tag checkout; stamp kernel
Makefile/dkms.conf versions, refuse unknown preexisting DKMS source, register/
build/install for running kernel as needed; verify selected module under
updates/dkms. If already loaded, do not unload; notice that reboot would
activate new build. Tools built with make, installed with wgquick/systemd.
Existing cidr-squash is accepted by command presence; absent builds configured
ref with CMake Release into /usr/local. `check` checks binaries, dry-run
modprobe and nDPI commit extension; `verify` additionally loads AWG and probes
nDPI. `--check` calls check-ready without package installation. Apply calls
verify before stop_mesh; preparation and activation locks are separate.

`server_deploy_guard.py#main` check-remove refuses SSH when the local session
address is an owned interface address or the route to the peer uses an owned
interface. Remove holds deployment lock, checks ownership and auth path,
stops mesh, destroys only owned sets, disables owned target, removes files,
reloads units/networkd and deletes only exact ledger-recorded auth lines.
Keys without ledger evidence stay. Stage cleanup runs in finally and its failure
sets status 1 even if actual apply/remove succeeded; result file written under
/run. `deploy_servers.py#deploy_one_to_host` avoids removing remote stage after
uncertain prepare and never retries a possibly submitted apply on another host.
A local temp directory is still removed on exit; remote stage can need manual
cleanup after inspection. --undeploy waits through systemd-run --wait --pipe;
success is not proof of future network reachability. Preserve independent SSH.

## Acceptance

Fresh and shared host, preflight refusal before downtime, suitable dependency
reuse, key-only SSH and foreign authorized_keys, repeat apply, reboot recovery,
partial AWG failure, uncertain submission, undeploy with independent SSH.
Inspect actual DKMS, networkd permissions, netfilter and Docker interactions.
Distinguish prepare vs activation error, check journal/networkctl/mandatory
units/links/routes/firewall. Offline preflight checks do not certify live
runtime; full shared-host and failure-path execution remains unverified.
