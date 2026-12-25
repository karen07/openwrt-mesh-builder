# Client access, LAN and local provisioning

## Authorization boundary

Required: VPN authentication and routing knowledge do not grant arbitrary
access. Access groups are router-local (`routers[].access`) and use trusted
or transit policy. TrustedAccess permits local router input and LAN;
TransitAccess denies them by default but has a DNS exception. Explicit
allow_to_router and allow_to_lan authorize other routers and their LANs.
Absent groups must not create empty zones. Client IPv4 uses the serving
router's global EXIT policy unless its fixed IPv4 appears in
`routers[].exit_route.access`; LAN device policies apply only to LAN source
addresses. See [firewall](firewall.md).

## Model and identity

`config_builder.py#build_config_data` and `config_loaders.py` validate group
name, protocol, policy, port, subnet, users and ACL; `access_model.py` only
resolves the serving router's public host. Router
must declare `public_endpoint`; membership in `mesh_hubs` is not required.
WG, AWG, OpenVPN x
trusted/transit are supported. Group ports unique per router and outside
20000-32767 infrastructure range; names and user IDs validated, duplicate
users rejected. Explicit remote ACL targets must exist and cannot name the
serving router. JSON subnet is canonical a.b.c.0/24; typed AccessGroup stores
a.b.c. LAN and Access must not overlap any other client or service network.
Access group names are also Linux interface names for WG/AWG and must not use
reserved stock network names (`loopback`, `globals`, `lan`, `wan`, `wan6`,
`lo`); the model rejects them before generated output changes. Target-specific
physical interface names remain an operator constraint.
`awg` belongs only to protocol amneziawg, nonempty base jc/jmin/jmax/s1-s4/h1-h4
required. `header_protection_key`, `rekey_after_time`, `rekey_timeout`,
`reject_after_time`, `keepalive_timeout`, `max_handshake_attempts` and
`persistent_keepalive` must be explicitly present. Optional signature strings,
padding and booleans default in `awg_model.py`/`default.py`; no Access-specific
automatic derivation in normal generation.

## Profile generation and retention

Required: individual Access identities are fixed in config and independent of
user order or deletion of other users. `config_builder.py#build_config_data`
requires each WG/AWG user to contain exactly name and ip; IP is a unique IPv4
host within .2-.254 of the group /24. OpenVPN users contain exactly name, cn
and ip; CNs are valid path segments, unique per group, must not equal `server`
or `DEFAULT`, and IP follows the same group range and uniqueness rules. Every
Access user therefore has a fixed IPv4. Egress policies are router-local
entries in `exit_route.access`, keyed by those fixed IPv4; group policy remains
authorization only. The router model requires every access-policy IPv4 to
belong to a configured Access user. Changing that user's IPv4 requires updating
the policy entry.
Empty user lists are accepted. Names are exact unique path segments per group.

`generate_access.py#build_access_state` returns network blocks and per-router
peer states. It creates WG/AWG server .1/24, explicit
client IP/32 and one routed allowed-IP per peer. Server and client private
keys come from separate named files in `materials/`; derive public keys from
private keys, not previous generated peers. `generate_clients.py` emits the
configured endpoint/port, router LAN .1 DNS, 1400 MTU and allowed IPs
0.0.0.0/0 and ::/0. Those settings are not IPv6 EXIT support. Group/client
directories are rebuilt by the generation wrapper, which removes `generated/`
first; `generate_clients.py` itself never deletes stale files, so a direct
`python3 -m tools.generate` run leaves stale client profiles and CCD entries
that `generated_files.py` then rejects. Empty groups are still created.
`generate.py#main` preserves Access material on every run; only mesh/EXIT
infrastructure force rotates keys. Persistent materials are not pruned when
groups/users disappear; their remaining paths fail generation until removed or
migrated. See [materials](materials.md).

OpenVPN has one Ed25519 CA per group in the same permanent Access group
layout as WG/AWG (see [materials](materials.md)). `local_ca_material`
loads or creates CA key/certificate, signs using temporary 0600 plaintext
key files. Server and named client certificate/key pairs are read from
separate persistent files. New client certificates use the explicitly
configured CN. `validate_keys.py#validate_openvpn_certs` verifies CA, key
correspondence, chain and configured CN. Changing a user's CN while keeping
an existing pair does not reissue automatically; validation fails. TUN/subnet
server allocates client IPs dynamically and pushes redirect-gateway def1 and
LAN DNS; not a WG static IP allocator. After clean generation and router
redeployment, only configured CNs may connect. Material retention is
intentional; reauthorizing an old CN also
reauthorizes old certificates with that CN. For a compromised key, remove
the old CN and issue a new identity with a new CN and key. Export decrypted
profiles only to intended users.

The WG/AWG server interface sets `defaultroute=0` and the shared tunnel MTU
option from `mtu_uci_options()`. Peer keepalive uses the group's
`persistent_keepalive` for AWG and `KEEPALIVE = 1` for WG, in the server peer
block and in the client `[Peer]`; `persistent_keepalive` is validated as a u16
range and is not emitted as an AWG interface option. The OpenVPN server
configuration additionally emits `dh none`, `keepalive 10 120`, `user nobody`,
`group nogroup`, `verb 0` and `mute-replay-warnings`. Signing and validation
use temporary directories under `LOCAL_TEMP_ROOT = Path.cwd()` with
context-manager cleanup; the explicit 0600 mode applies to decrypted copies,
not to keys written by OpenSSL. Access material is never rotated by generation.

## Profile edge cases and external authentication

`openvpn_model.py` builds proto none/device=<group> for netifd and an enabled
OpenVPN UCI instance pointing to /etc/openvpn/<group>/server.ovpn. It embeds
CA/cert/key, uses TUN/subnet and TCP (`tcp-server`/`tcp-client`), pushes IPv4
redirect-gateway and DNS,
with persistent key/tun and configured data ciphers (see default.py).
Server config requires `client-config-dir /etc/openvpn/<group>/ccd` and
`ccd-exclusive`. The generated CCD directory is 0755, with exactly one
0644 file per configured CN, including no files for an empty group. Each file
contains `ifconfig-push <ip> 255.255.255.0`. Client `.ovpn` profiles do not
change.
No DEFAULT fallback file is generated. Files must be readable by the
unprivileged OpenVPN process. Regenerate before building from a Git checkout
if empty generated directories are missing. Client profiles require
`verify-x509-name server name` in addition to CA verification; existing
profiles must be replaced or edited once. No CA or certificate rotation,
CRL or live revocation mechanism is introduced.
`openvpn_pki.py#issue_ed25519_cert` creates serial state in a temporary
directory, not the retained ca.srl file. Missing CA or inline
material may trigger generation; a partial CA replacement with old leaf certs
can later fail validation. See [materials](materials.md) for key handling.

`validate_access.py` validates server/client interface and peer options,
address, endpoint, port, keepalive, key correspondence and selected OpenVPN
config lines/UCI sections, including both CCD directives and exact server
CN verification. The generated-files validator checks exact CCD membership,
per-CN content and directory/file permissions. It does not negotiate
a connection or inspect
installed firewall behavior. DHCP MACs normalize uppercase; reservation
names are case-insensitive, unlike exact user-name duplicate detection.

## LAN and firstboot

LAN .1 is gateway. `config_dhcp_model.py#load_dhcp_config` validates DHCP
reservation names case-insensitively, distinct IP/MAC, MAC format, available
canonical LAN IP (not network/broadcast/.1). Optional dhcp_options must be
nonempty CODE,VALUE strings, \<=256 printable ASCII excluding single quote;
tag is lower-case host name with dns suffix if all option codes are 6,
otherwise dhcp. `generate_dhcp.py` emits generated dhcp_part; local DNS naming
is owned by [dns](dns.md). Do not edit generated sections as source.

Wi-Fi blocks wifi_2g/wifi_5g/wifi_6g configure SSID/key; omission disables
corresponding generated radio. `generate_router_misc.py` and
`firstboot-maximize-wifi.uc` handle UCI and board capabilities. Select newest
supported mode, then widest listed supported width; the maximizer does not
check a separate max_width property or skip disabled radios. WPA2, SAE mixed
and SAE by band. Demo 6 GHz does
not imply physical hardware support. PPPoE optional username/password/MTU,
default 1480, range 1280-1492. MAC filtering is not a JSON feature.

## ACL and artifact validation details (observed)

`config_loaders.py#load_firewall_targets` accepts null (empty), one string or
an array of nonempty strings. Names are exact router names or `all`; duplicates
are removed in input order. `config_builder.py#build_config_data` rejects an
explicit self-target even when `all` is also present. `all` expands to every
other router, regardless of other listed targets (`config_firewall_model.py`).
LAN and Access ACLs are separate source subnet records; source name is the
router or Access interface, not the user. Router vs LAN selects INPUT vs
forward authorization at the destination, not a local route installation.
Access interface names must be valid Linux interface names and unique per
router. AWG base integer fields are coerced with int(), not strict JSON
integer type checks; optional strings are stripped/coerced, bool flags require
actual bool. Explicit null string option falls back to empty/default. The same port cannot be used by another Access group even if TCP/UDP
differ. Port validation uses isinstance(int), unlike PPPoE MTU's exact int
check; bool is not explicitly excluded by that predicate. See schema for
accepted shapes. `awg_model.py#validate_awg_options` enforces runtime Jc/Jmin/
Jmax/S1-S4 limits, four pairwise-disjoint inclusive H ranges and v3 u16 values
or ranges (0..65535); empty content padding allowed. A nonempty header key
must decode from base64 to 32 bytes and meet minimum S1-S4 padding.
`validate_awg_helpers.py` checks model options and absent stale I1-I5 in UCI;
CONF checks all mapped AWG options including absent optional values. Access
validator checks expected WG/AWG peers by description, their routed /32 and
keepalive, server public key in each client, exact endpoint/DNS and client
AllowedIPs. Key correspondence is independently checked by validate_keys.
OpenVPN UCI is absent without groups; otherwise exactly one enabled section
per group with config/cd and no extra options/lists. OpenVPN line checks are
not complete option allowlists or handshake tests. The generated protocol is
TCP, and the router WAN ACL and validator both use TCP for these groups.

## Firstboot capability selection

`firstboot-maximize-wifi.uc` reads /etc/board.json and UCI wifi-device sections.
Missing path/band, unknown band or missing capability data skips selection.
Match board WLAN path as scalar or array member, then band (2G/5G/6G). Try
EHT, HE, VHT, HT in that order, each with 320/160/80/40/20 MHz in descending
order; first mode present in info.modes wins. Emit UCI htmode and optional
board default_channel, then stop at the matched board entry. Output is applied
by `97-owmb-defaults` UCI batch; no disabled flag or max_width check exists in ucode.
It does not itself enable a radio. `load_wifi_config` only checks nonempty
SSID/key; no radio discovery or passphrase-length enforcement in that loader.
DHCP tag syntax checks CODE,VALUE and safe printable text, not semantic validity
of each DHCP option. PPPoE requires nonblank credentials and exact integer MTU.

## Acceptance and reverse dependencies

Group change affects typed model -> both endpoint profiles/keys -> network,
ACL/firewall -> Babel redistribution -> exact EXIT union -> counter ranges
-> deployment collision checks. Review [topology](topology.md),
[monitoring](monitoring.md), [server-deployment](server-deployment.md).
Validate `validate_access_links`, `validate_router_keys`, `validate_openvpn_certs`
and tunnel correspondence. Exercise all six protocol/policy pairs, real
trusted/transit INPUT, LAN and remote ACL both directions, address changes,
client deletion, empty groups, and server impersonation using a client cert.
Acceptance: unchanged CA/leaf materials on regeneration; removed CN rejected
after redeploy; remaining clients connect; wrong server CN rejected; no
changes to other protocols. For an OpenVPN group verify all users receive
their configured addresses and client `.ovpn` bytes stay unchanged. Exercise
per-user Access policies for all modes
and both Access zones, inheritance, and removal cleanup. Actual VPN handshakes and target permissions
remain unverified in this review.
