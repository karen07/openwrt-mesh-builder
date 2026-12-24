# Local DNS, upstream policy and DoH recovery

## Local namespaces

Required: router and DHCP names must not collide; DNS must not grant network
access. `generate_dhcp.py` maps mesh.ru to serving LAN .1, permitted remote
routers to <router>.mesh.ru. Records derive from router and Access
allow_to_router (union across groups, not per-query ACL); lower-case names
with underscores converted to hyphens, anonymous hostrecord sections.
`default.py` owns MESH_DNS_DOMAIN and DHCP_DNS_DOMAIN;
DHCP clients use lan.mesh.ru. Bootstrap declares /mesh.ru/ local, including
unknown names and subdomains; it overrides less-specific provider ru rule.
Only use a public zone if owned. Client must use its router DNS; independent
DNS/DoH or caches may bypass intended behavior. DHCP reservations are in
[access](access.md).

## Generation-time country mapping

Single source EXIT_DIRECT_COUNTRIES; `ExitDirectConfig.countries` drives IP
lists and `.domains` drives dns_failover.main.provider_domain. `country_domains.py`
fetches IANA TLD list and ICANN IDN ccTLD Fast Track once during normal generation.
`parse_sources` expands table rowspan/colspan, reads Primary String and Desired
Variant String(s), filters IDN against IANA delegation. Match two-letter codes
(gb also uk); no inferred historical/regional aliases (su not ru, hk not cn).
`_validate` requires >=200 country entries and >=30 IDN countries, unique valid
domains. ru/cn/by example: ru, xn--p1ai, cn, xn--fiqs8s, xn--fiqz9s, by, xn--90ais.
Suffix matches include subdomains. ASN/static IP inputs do not define domains.
No delegated domain means no DNS rule, not deletion of country IP policy.

`refresh_country_domains` uses curl 5 s connect/15 s max/20 s wrapper; no
persistent cache or fallback guessing. Missing/invalid registry stops generation.
Skip-direct-downloads skips both dynamic country/ASN IP and national DNS data;
package update and standalone validation do not fetch registries.
Normal generator passes same registry mapping to model and UCI validation;
standalone validation checks syntax, uniqueness, cross-router equality, not
registry membership. National TLD is not IP geography. `update-ipsets.sh` and
`dns-failover.sh` remain independent at runtime.

## Registry parser failure and input contract

`country_domains.py#parse_sources` lowercases the root labels, adds exact
ASCII two-letter TLDs, maps gb to uk if delegated, and expands logical columns
of outer HTML tables with rowspan/colspan. Only rows after a matching header
are read; desired variants column is required by lookup even if absent from
an altered header, so that malformed table raises ValueError. Nested table
contents are ignored. IDNs are extracted from primary and variant text and
accepted only when present in IANA root. Output orders the matching ASCII
country label first, then other labels lexically. Validation checks minimum
mapping size and IDN country count, syntax and duplicates, not completeness
against every country. `domains_for_countries` preserves requested country
order, de-duplicates domains, returns empty for unknown countries/missing
mapping. Registry changes can require a parser update, not runtime download.
`refresh_country_domains` handles OSError/ValueError/TypeError and exits;
other unexpected exceptions are not a supported recovery mechanism.
`parse_sources` skips rows shorter than the highest required header column
without reporting them, and a non-integer `rowspan`/`colspan` raises ValueError
that `refresh_country_domains` turns into `die`. IDN labels are extracted with
an unanchored pattern from primary and variant text.

## Upstream selection (observed)

Owner: `templates/router/files/etc/scripts/dns-failover.sh`, its procd init
script and the https-dns-proxy UCI template; generator defaults and the
firstboot bootstrap are cross-owner ([provisioning](provisioning.md),
[exit](exit.md), [access](access.md)). Startup reads
probe domain, interval, resolv path, wait limit, provider domains; waits up to
300 s for provider resolv entries (`/tmp/resolv.conf.d/resolv.conf.auto`).
`build_endpoints` reads DoH loopback ports in UCI order and provider DNS
addresses at port 53 on each iteration. Startup waits even if DoH exists;
once does not wait. `nslookup_ok` checks exit status only, unlike doh_probe.
`best_available_endpoint` probes
candidates; first responding wins, else last configured candidate. The probe
domain is required from `dns_failover.main.domain`: the worker has no default
and exits 1 when it is missing, for `run` and `once`; the generator supplies
`google.com`. Interval defaults to 5 s. Selection can fail back. This is DNS
reachability, not verification of the full internet path.

`apply_once` checks current dnsmasq server value and provider suffix settings,
`set_dnsmasq_server_endpoint` replaces the server list with the cross-product
of provider domains and provider DNS, then selected default; commits dhcp
and restarts dnsmasq. No independent pending restart file as in EXIT apply.
A full replacement removes manually appended server list values; while the
selected target and expected forwards are unchanged, extra entries (including
portless servers the current-endpoint lookup does not recognize) remain.
Other dnsmasq options, including the local zone, are retained. A failed
restart after successful commit can leave UCI matching
while live daemon does not. Next cycle can skip restart; inspect actual
process and queries. DoH routing policy is separate ([exit](exit.md)); DNS
fallback and routing change are not an atomic transaction.

`get_nameservers_from_resolv` turns every `nameserver` line into an endpoint
without filtering the address family, so an IPv6 provider resolver yields an
ambiguous `<ipv6>:53` probe and fallback argument. The https-dns-proxy template
fixes `resolver_url`, `bootstrap_dns` and `listen_port` per instance, and its
named `main 'config'` section is not enumerated by the worker's
anonymous-section loop. `set_dnsmasq_server_endpoint` stages
`uci del dhcp.@dnsmasq[0].server` before re-adding forwards, so a later
`add_list` failure leaves the deletion uncommitted for any subsequent
`uci commit dhcp`.

## DNS worker lifecycle and stale rules

The example DoH UCI order is Cloudflare port 5060, Google 5061, OpenDNS 5062;
force_dns=0 and dnsmasq_config_update=- leave policy with this worker. The
worker reads its own UCI at process start; DoH port list and provider resolv
contents are read each iteration. `dns-failover` init registers a procd
command with stdout/stderr, START=99, but does not register respawn or config
reload triggers. Startup exits with error if no nameserver record appears
within the configured wait; once can work without that wait. There is no
explicit worker lock. Do not infer the https-dns-proxy unlimited respawn
policy applies to dns-failover itself.

`dnsmasq_provider_domains_configured` checks presence of every currently
expected forward, not exact equality of the list. If the selected default
endpoint stays the same and expected forwards are a subset of old entries
(e.g. one provider DNS disappears), stale entries can remain. A changed target
or missing forward triggers a full replacement. No endpoints logs warning and
leaves previous config. The normal nslookup has no explicit timeout in this
script; do not assume 5 s hard upper bound per cycle. Provider domain forwards
are configured irrespective of the selected default DoH; lookup success is
not a validation of every national suffix or provider endpoint.

## Independent recovery of live but hung DoH

Required: repair unresponsive instances, including inactive candidates,
without adding a daemon or restarting all DoH. Keep existing service entry
point (no explicit run argument needed) and rely on procd for process lifetime.
`run` calls apply_once, then recovery_tick when monotonic next_recovery due,
then sleeps interval. `once` only applies upstream selection. Recovery period
60 s after completion of each sweep, not fixed wall clock. Sequential probes
can lengthen normal failover cycle. Uses /proc/uptime.

`doh_probe`: A query via nslookup, timeout 3 s, retry 1; success needs Name
then Address in output, not merely a running PID. `recovery_tick` intersects
current failures with two preceding windows; three consecutive failures make
eligible. Success clears that endpoint's streak. Choose an eligible endpoint
not yet tried in current rotation, reset rotation if all tried. Reprobe
candidate; if recovered, clear both failure windows and do not signal.
Otherwise advance per-router next_restart by 300 s, even if request fails.

`doh_restart_instance`: ubus service list (3 s timeout) selects exactly one
https-dns-proxy instance with executable /usr/sbin/https-dns-proxy and matching
-p port, running=true, respawn.retry=0. Only then request service signal 9
for that instance. Ambiguous/missing/not running/no unlimited respawn/ubus
failure prevents signal. Missing process is procd responsibility; bootstrap
sets respawn 3600 30 0. No whole-service stop/start, PID files or DNS/EXIT
configuration changes as part of recovery. Cooldown/rotation in process
memory; restart resets them. Common network failure may trigger one needless
restart; signal success does not prove DNS recovery.

Restart requests depend on `jq` in addition to `ubus`: a missing or failing
`jq` makes every request return 1 with only a debug log. `log_debug` is gated
by `LOG_DEBUG=1`, so a failed apply, an unchanged configuration and a refused
signal are silent by default. The rotation is also reset when a sweep finds no
failures, and failure windows keep advancing during the cooldown. Any argument
other than `run` or `once` prints usage and exits 2; `TERM`/`INT` logs
"service stopped" and exits 0.

## Acceptance and source anchors

Generation: `country_domains.py`, `config_exit_model.py`, `generate_dhcp.py`,
`generate_router_misc.py`, `generate_runtime.py`, `validate_uci.py`.
Verify local names, unknown local names, national suffix and source failures,
priority/failback, stale UCI/live process mismatch, hung vs missing instance,
ambiguous match, simultaneous failures, cooldown after failed signal and
clock changes. Actual OpenWrt ubus/procd/DoH behavior and exhaustive registry-format tests
remain runtime/test evidence gaps, separate from the documented static contract.
