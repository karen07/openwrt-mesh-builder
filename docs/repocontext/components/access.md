# Client access, LAN and local provisioning

## Authorization boundary

Required: VPN authentication and routing knowledge do not grant arbitrary
access. Access groups are router-local (`routers[].access`) and use trusted
or transit policy. TrustedAccess permits local router input and LAN;
TransitAccess denies them by default but has a DNS exception. Explicit
allow_to_router and allow_to_lan authorize other routers and their LANs.
Absent groups must not create empty zones. Client IPv4 uses the serving
router's global EXIT policy, not per-LAN-device settings. See [firewall](firewall.md).

## Model and identity

`config_builder.py#build_config_data`, `config_loaders.py`, `access_model.py`
validate group name, protocol, policy, port, subnet, users and ACL. Router
must have public access endpoint (spine or access_only). WG, AWG, OpenVPN x
trusted/transit are supported. Group ports unique per router and outside
20000-32767 infrastructure range; names and user IDs validated, duplicate
users rejected. Explicit remote ACL targets must exist and cannot name the
serving router. JSON subnet is canonical a.b.c.0/24; typed AccessGroup stores
a.b.c. LAN and Access must not overlap any other client or service network.
`awg` belongs only to protocol amneziawg, nonempty base jc/jmin/jmax/s1-s4/h1-h4
required; omitted optional 3.x parameters derived and validated by awg_model.

## Profile generation and retention

`generate_access.py#build_access_state` creates WG/AWG server .1/24,
client .(2 + user index)/32 and one routed allowed-IP per peer. Existing
server material comes from UCI; client material from named profile; existing
peer public key can be reused. Reordering users can change IP without
changing keys. `generate_clients.py#build_wireguard_client_conf` emits public
endpoint/port, router LAN .1 DNS, 1400 MTU and allowed IPs 0.0.0.0/0 and ::/0.
Those client settings are not IPv6 EXIT support. Group/profile reconciliation
removes stale files. `generate.py#main` uses access_force=False even with
infrastructure force. See [materials](materials.md).

OpenVPN has separate generation (`generate_clients.py#generate_openvpn_access`,
`openvpn_model.py`, `openvpn_pki.py`). `local_ca_material` keeps per-group
Ed25519 CA key/certificate, signs using temporary 0600 plaintext key files.
`ensure_openvpn_server_conf` reuses existing inline cert/key unless absent or
forced. `ensure_openvpn_client_material` reuses named profile; new CN is
positional clientN. `validate_keys.py#validate_openvpn_certs` verifies CA,
key correspondence, chain and expected CN in current order. Reordering can
therefore cause CN mismatch with reused certs. TUN/subnet server pushes
redirect-gateway def1 and LAN DNS; not a WG static IP allocator. Removal of
a profile is not proof of certificate revocation on an already deployed server.
Export decrypted profiles only to intended users.

## Profile edge cases and external authentication

`config_builder.py#build_config_data` requires the users field to be a list,
rejects exact duplicate user names, and accepts an empty list. No explicit
maximum user count is enforced there; the sequential WG host allocator in
`generate_access.py#build_access_state` has no independent capacity guard.
Do not assume the model ensures a usable /24 address for arbitrary list size.
WG/AWG peer identity prefers existing UCI public key only when the matching
client private profile exists; otherwise a new pair is generated. A stale
public key with a valid private profile can fail the later correspondence
validator. `generate_clients.py#generate_wireguard_client_files` reconciles
group directories from peer states, so zero-user groups can have an interface
but no retained client directory. `generated_files.py#validate_generated_files_exist`
requires that directory even for an empty user list: generation/validation
are inconsistent for this model-accepted case. OpenVPN groups generate a server even
without client profiles. Protocol changes must reconcile both directory trees.

`openvpn_model.py` builds proto none/device=<group> for netifd and an enabled
OpenVPN UCI instance pointing to /etc/openvpn/<group>/server.ovpn. It embeds
CA/cert/key, uses TUN/subnet and TCP (`tcp-server`/`tcp-client`), pushes IPv4
redirect-gateway and DNS,
with persistent key/tun and configured data ciphers (see default.py). The
client template has no explicit server-role verification directive such as
remote-cert-tls server; certificate verification scope is not a security
certification. Removing a named client file does not create a CRL or revoke
an issued cert. `openvpn_pki.py#issue_ed25519_cert` creates serial state in a
temporary directory, not the retained ca.srl file. Missing CA or inline
material may trigger generation; a partial CA replacement with old leaf certs
can later fail validation. See [materials](materials.md) for key handling.

`validate_access.py` validates server/client interface and peer options,
address, endpoint, port, keepalive, key correspondence and selected OpenVPN
config lines/UCI sections. It does not negotiate a connection or inspect
installed firewall behavior. DHCP MACs normalize uppercase; reservation
names are case-insensitive, unlike exact user-name duplicate detection.

## LAN and firstboot

LAN .1 is gateway. `config_dhcp_model.py#load_dhcp_config` validates DHCP
reservation names case-insensitively, distinct IP/MAC, MAC format, available
canonical LAN IP (not network/broadcast/.1). Optional dhcp_options must be
nonempty CODE,VALUE strings, \<=256 printable ASCII excluding single quote;
tag is lower-case host name with dns suffix if all option codes are 6,
otherwise dhcp. `generate_dhcp.py` emits managed dhcp_part; local DNS naming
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
actual bool. Explicit null string option falls back to empty/default rather
than the derived value. The same port cannot be used by another Access group even if TCP/UDP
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
by firstboot UCI batch; no disabled flag or max_width check exists in ucode.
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
client deletion and revocation. Real clients, certificate revocation and all
profile combinations are not verified in this review.
