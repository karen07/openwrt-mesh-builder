# DNS, national domains and DoH recovery

`dnsmasq` serves local names and selected upstream; `https-dns-proxy` exposes
local DoH endpoints. `generate_dhcp.py` always maps `mesh.ru` to the serving
router LAN .1 and `<router>.mesh.ru` to permitted routers. `MESH_DNS_DOMAIN`
and `DHCP_DNS_DOMAIN` in `default.py` select local `mesh.ru` and DHCP
`lan.mesh.ru` so client and router names cannot collide. Bootstrap sets local
zone `/mesh.ru/` and DHCP domain; unknown names are not forwarded, including
`lan.mesh.ru`. Only use a public zone if owned. Local zone is more specific
than provider `ru` rule. Client must use its router DNS; external DNS/DoH or
stale cache can bypass the intended local result. `routers[].dhcp_hosts`
contains IP/MAC reservations and optional DHCP options; dnsmasq tags generated;
`dhcp_part` fully owned by generator.

## Upstream selection

`dns-failover.sh#build_endpoints`, `#best_available_endpoint`, `#apply_once`
read local DoH UCI and provider DNS, probe candidates in priority order, select
first responding endpoint, fall back to last configured candidate if none
respond (not guaranteed usable). Periodic re-evaluation (default 5 s; probe domain google.com) allows failback.
Provider resolv file default `/tmp/resolv.conf.d/resolv.conf.auto`; initial wait
up to 300 s.
Rebuild the managed dnsmasq UCI `server` list only as needed; retain local
domain settings. This replaces manually added entries in that list.
DoH process has separate global EXIT policy; DNS can fall back to provider
according to its own policy, not an atomic transaction with EXIT routing.

## Recovery

Same existing single procd `dns-failover` worker, no extra daemon or package.
`recovery_tick` visits all configured DoH endpoints every 60 s using monotonic
`/proc/uptime`; sequential probes can delay ordinary failover. Three consecutive
failed A probes (3 s timeout) make a candidate; success resets streak. Recheck
candidate and recover at most one instance per router per five minutes;
round-robin over persistent failures, initial UCI order. `doh_restart_instance`
uses `ubus service signal` SIGKILL only for a running uniquely matched `-p`
instance with unlimited respawn. Failed ubus, ambiguous match or inactive
respawn prevents signal. Missing process is procd responsibility
(`respawn 3600 30 0` from bootstrap). No full DoH stop/start, PID files or
recovery changes to dnsmasq. A common network failure may cause an unnecessary
single restart request, not mass restart. Signal success is not DNS recovery.

## Shared country policy

`EXIT_DIRECT_COUNTRIES` is the single generation-time country list.
`ExitDirectConfig.countries` drives IP list generation; `.domains` drives
`dns_failover.main.provider_domain`. `country_domains.py` fetches IANA TLD list
and ICANN IDN ccTLD Fast Track once for normal generation. Two-letter delegated
TLDs match codes (gb also uk); IDNs are parsed from Primary String and Desired
Variant String(s), filtered against IANA delegation. No historical/regional
aliases (su not ru, hk not cn). Example ru/cn/by yield ru, xn--p1ai, cn,
xn--fiqs8s, xn--fiqz9s, by, xn--90ais. Match suffix and all subdomains.
ASN/static IP inputs do not determine DNS domains. No local cache or fallback;
fetch/parse/incomplete registry failure stops generation. `--skip-direct-downloads`
skips national zones as well as dynamic prefixes. Clean, package update and
standalone validation do not fetch registries. Generation passes same registry
data to model and UCI validation; standalone validation checks syntax,
deduplication and cross-router equality, not registry membership. No runtime
coupling between `update-ipsets` and `dns-failover`; each reads its generated
config. National TLD does not establish IP geography. No delegated TLD means
no DNS rule, not deletion of country IP policy.

Anchors: `tools/country_domains.py`, `config_exit_model.py`, `generate_dhcp.py`,
`generate_router_misc.py`, `generate_runtime.py`, `validate_uci.py`,
`routers/example/files/etc/scripts/dns-failover.sh`, `etc/init.d/dns-failover`,
`etc/config/https-dns-proxy` under router template. Acceptance: local names,
unknown local names, provider suffix, upstream failure/failback, hung and
missing DoH, simultaneous failures, and monotonic cooldown on real OpenWrt.

## Configuration and failure distinctions (observed)

`dns-failover.sh` reads probe domain, interval, resolv path, wait limit and
provider domains at process start; DoH and provider endpoint lists are read
again each cycle. `build_endpoints` concatenates DoH loopback ports in UCI
order, then provider addresses from resolv with port 53. `nslookup_ok` uses
exit status only; `doh_probe` uses explicit A query and verifies an answer.
They are distinct checks. On startup the run mode waits for a provider
nameserver even if a DoH endpoint exists; once does not perform that wait.

`set_dnsmasq_server_endpoint` removes existing server entries, adds the
cross-product of configured provider domains and current provider DNS,
adds the selected default, commits dhcp and restarts dnsmasq. No independent
pending restart file exists here (unlike EXIT reconciliation). If commit
succeeds but restart fails, the next cycle can see matching UCI and skip
restart; matching UCI is not proof of actual DNS process state. Record this
as an observed recovery limitation; inspect service state and actual queries.

`recovery_tick` intersects two preceding failure windows with current failed
probes. Recheck success clears both failure windows; a failed recheck advances
cooldown even if the ubus signal is refused. Cooldown and rotation are in
process memory, not persisted across restart. The worker does not make an
EXIT choice or restart dnsmasq as part of DoH process recovery.

`country_domains.py#parse_sources` expands table rowspan/colspan and maps
only IDNs present in IANA root; `_validate` requires >=200 country entries
and >=30 with an IDN, valid unique domains. Missing registry coverage aborts,
not a fallback to guessed zone names. `refresh_country_domains` uses curl
5 s connect / 15 s max / 20 s wrapper; no local cache is written.
