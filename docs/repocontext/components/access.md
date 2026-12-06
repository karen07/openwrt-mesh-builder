# Access clients and LAN configuration

Access groups in `routers[].access` produce server-side interfaces and client
profiles for AmneziaWG, WireGuard and OpenVPN. Trust does not follow from a
VPN connection: TrustedAccess permits local router input; TransitAccess
limits local input (separate DNS exception) and does not automatically grant
local LAN. `allow_to_router` and `allow_to_lan` explicitly authorize remote
routers and LAN; absence of a group must not create an empty firewall zone.
The firewall decides access before the global IPv4 EXIT policy. Individual
EXIT devices refer to LAN IPs, not universal Access identities. Client and
server profile changes must remain consistent.

`config_builder.py`, `config_loaders.py`, `access_model.py`, `awg_model.py`
load/validate protocol, group policy, users, network, ports and ACLs.
`generate_access.py`, `generate_clients.py`, `openvpn_model.py`, `openvpn_pki.py`,
`generate_firewall.py` build profiles, UCI, keys/certificates and permissions;
`validate_access.py`, `validate_keys.py`, `validate_tunnel_files.py` check
output. LAN and Access network /24 prefixes are exact, nonoverlapping;
JSON uses canonical IPv4 `a.b.c.0/24`; the typed AccessGroup stores only
`a.b.c` (without `.0/24`). Include every Access
subnet in EXIT guard, NAT, preflight and accounting; do not assume 192.168/16.
See [firewall](firewall.md) and [monitoring](monitoring.md).

Access AWG requires base jc, jmin, jmax, s1-s4 and h1-h4; omitted optional
3.x options are derived; an entirely absent/empty AWG block is invalid.
The example covers all three protocols x both policies, not all combinations.
Preserve access secrets on normal generation and infrastructure `--force`.
See [materials](materials.md).

LAN gateway .1; `dhcp_hosts` reservations and per-host DHCP options from
`config_dhcp_model.py`/`generate_dhcp.py`, not edits to generated `dhcp_part`.
Wi-Fi blocks `wifi_2g`, `wifi_5g`, `wifi_6g` and optional PPPoE in router model;
missing Wi-Fi block disables corresponding generated radio configuration.
6 GHz syntax does not prove a physical radio exists (demo example is illustrative).
PPPoE MTU default 1480, range 1280-1492. MAC filtering is not a JSON feature.

Acceptance: profile/interface/keys match, all six protocol/policy pairs can
be generated, validate distinct networks and allowed destinations, exercise
actual trusted/transit INPUT and remote LAN access on target firmware.

## Configuration-to-profile correspondence (observed)

`config_builder.py#build_config_data` checks group names and UDP/TCP port
numbers per router, disallows ports in the infrastructure range 20000-32767,
validates user identifiers and rejects duplicate users within a group. Every
router with Access needs an entry in `access_endpoints` (public mesh hub or
access-only endpoint). An AWG block is protocol-specific; other protocols
must not carry it. Explicit remote ACL targets must be existing routers and
cannot name the serving router (local zone policy owns that decision).

`generate_access.py#build_access_state` assigns WG/AWG server .1/24 and
client .(2 + user index)/32, with one routed allowed-IP on the server peer.
Existing server private material comes from network UCI; client material comes
from its named profile; the existing peer public key can be reused. Thus
reordering users can change IPs without rotating keys. `validate_access_links`
and `validate_router_keys` are required for checking both sides. OpenVPN takes
the separate `generate_clients.py#generate_openvpn_access` / client PKI path.
`generate.py#main` passes `access_force=False` even with infrastructure force.

`generate_clients.py#build_wireguard_client_conf` uses public endpoint and
port, router LAN .1 DNS, 1400 MTU and allowed IPs 0.0.0.0/0 and ::/0. Those
client allowed IPs do not imply server-side IPv6 EXIT support. Group/profile
reconciliation removes stale generated client files; never assume a deleted
user's old key remains recoverable from the generated tree. Export decrypted
profiles only to authorized users; see [materials](materials.md).

When adding a group or changing protocol, trace typed group -> network and
client config -> firewall/ACL -> Babel redistribution -> exact EXIT network
union -> counter ranges -> deployment preflight. Compare both traffic
directions and trusted/transit local input, not just a successful handshake.

OpenVPN lifecycle: `openvpn_model.py#local_ca_material` keeps one CA directory
per group, generates missing Ed25519 CA key/certificate, and uses temporary
0600 plaintext key files for signing. `ensure_openvpn_server_conf` reuses
existing inline certificate/key unless absent or forced. `ensure_openvpn_client_material`
reuses the profile named by user; new certificates use positional CN `clientN`.
`validate_keys.py#validate_openvpn_certs` checks CA, key correspondence, chain
and expected CN including current user order. Reordering existing OpenVPN users
can therefore cause CN mismatch with reused certificates; do not assume arbitrary
reordering is safe. The generated OpenVPN server pushes redirect-gateway def1
and LAN DNS, uses TUN/subnet and inline CA/cert/encrypted key. It is not a
per-user static WG address allocator. Actual certificate revocation behavior
is outside this review; removal of generated profiles alone is not proof of
revocation on an already deployed server.
