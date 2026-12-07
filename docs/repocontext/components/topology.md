# Topology and transport

## Contract and scope

Required: a routed L3 fabric with independent encrypted transport, routing,
access authorization and egress selection. The generator defines a fixed graph;
no central runtime controller, L2 extension, peer discovery or hole punching.
The canonical model is `ConfigData` from `tools/config_builder.py`.

## Graph construction

Observed in `tools/config_loaders.py#load_mesh_hubs_and_access_endpoints` and
`tools/link_model.py#mesh_link_specs`:

| Edge | Construction | Initiator |
| --- | --- | --- |
| Leaf-spine | Every non-spine router x every public spine | Leaf |
| Spine ring | Sorted spine names, one full-duplex tunnel per edge | Clockwise |
| Router-EXIT | Every router x public EXIT | Router |
| Reverse EXIT | Every EXIT x public spine | EXIT |
| EXIT ring | Global AUTO order filtered to public EXIT | Clockwise |

`access_only` belongs to access_endpoints but not mesh_hubs; it is a leaf in
the infrastructure graph. Each access endpoint has a unique nonempty IPv4
listen address within that collection. A reverse-only EXIT is excluded from
the public EXIT ring. `stable_model.py#ring_link_pairs` emits zero edges for
one node, one edge for two, otherwise a closed ring. Links are full-duplex.

Identity is oriented: `mesh_link_specs` returns (listener, initiator), while
`exit_exit_link_pairs` returns (initiator, listener). Do not transpose these
when deriving keys, ports, addresses, local interface names or endpoints.
Changes to the global AUTO order can change public EXIT ring identities.
See [exit](exit.md) for policy and [materials](materials.md) for key reuse.

## Allocation and protocol correspondence

| Address pool | Meaning |
| --- | --- |
| 10.255.0.0/16 | infrastructure /31 links |
| 10.254.0.0/24 | EXIT marker/IPIP /31 pairs |
| 10.254.1.0/24 | EXIT node-management /31 pairs |

LAN and Access are exact nonoverlapping /24 networks, disjoint from all
three pools. LAN .1 is the router. Allocation is reproducible for identical
key sets, not a persisted IPAM. `stable_model.py#stable_unique_values` sorts
keys, hashes key/purpose/attempt with BLAKE2s, maps into an inclusive range,
and retries collisions up to range size. The avoiding variant reserves values.
Adding/removing keys may change allocations for other keys on collision.

`net_model.py#generated_exit_announce_network` and
`#generated_exit_node_network` allocate independently from sorted EXIT names;
AUTO preference alone does not affect those two pools. Marker/IPIP receiver
uses the second address of its pair; node uses the first of its own pair.
`ipv4_to_link_local` embeds the decimal octet strings in a fe80::/64 literal;
use the shared helper, not an independently formatted hex representation.

`link_model.py`, `net_model.py`, `stable_model.py`, `identifiers.py`,
`link_alias_model.py` and `tunnel_model.py` own address/name/port derivation.
`generate_mesh.py` and `generate_exit.py` emit both ends. Validate addresses,
link names, ports, keys and endpoints with `validate_network.py`,
`validate_ports.py` and `validate_tunnel_files.py`.

## Allocation priority, ports and names

Observed in `link_model.py#stable_infra_link_pair_indices`,
`#stable_exit_exit_link_network_for` and `#stable_exit_reverse_link_network_for`:
base allocation reserves every mesh key and every router x EXIT key, including
unused direct links of reverse-only EXITs. The EXIT ring allocates avoiding
all base indices; reverse EXIT links avoid both sets. This preserves earlier
allocation groups when only later groups change. A /16 has 32768 /31 slots;
counting deployed links alone underestimates allocation usage. Missing key,
invalid range, excess keys/reservations or failure to find a free hashed
slot aborts. The allocator tries at most span hashes per key; it is not a
linear probe and does not guarantee success even with a free slot.

Mesh and public EXIT listener ports are allocated per listener from the
infrastructure range. Reverse connections reserve mesh ports on their spine;
EXIT ring ports reserve router-EXIT ports independently on both EXIT endpoints
(including the outbound endpoint, which also has a ListenPort).
`compute_exit_exit_link_params` normalizes argument order to ring orientation;
first /31 address belongs to the clockwise initiator for the EXIT ring,
and to the listener for other link types. `generate_exit.py#build_exit_exit_server_conf`
emits Endpoint at both public ring ends, not just the oriented Out side.

Router interface names are peer name plus In/Out. EXIT config aliases are
SHA-256(kind + NUL + first name + NUL + second name), first 8 hexadecimal
characters plus In/Out as applicable (`link_alias_model.py`). These names
hide literal router names, not an authenticated or collision-free identity.
`identifiers.py` enforces visible Linux name length \<=15 ASCII bytes; EXIT
names \<=8 uppercase ASCII bytes starting with a letter. Listen addresses
must be canonical IPv4 without port, not unspecified/loopback/link-local/
multicast/limited broadcast; this is not a check of public routability.

`validate_network.py` checks first/second /31 order, address uniqueness,
subnet overlap and link-local correspondence; `validate_ports.py` checks
expected and actual local UCI listeners including OpenVPN ports, plus
model-derived EXIT listeners. Actual Linux host sockets/DNAT are checked
separately by deployment. `tunnel_model.py#ipip_mtu_value` uses explicit
IPIP MTU, otherwise tunnel MTU minus 20, otherwise no MTU option.

## AWG and Babel

Underlay provides IP/UDP and NAT traversal by outbound initiation. Infrastructure
AWG provides authenticated encrypted P2P interfaces. No per-link ordinary
internet default route. `awg_model.py#awg_for_infra_direction` uses one link
identity for S1-S4, H1-H4 and HeaderProtectionKey, and ordered source/destination
for Jc/Jmin/Jmax, I1-I5 and timer ranges. `stable_awg_header_protection_key` is
HMAC-SHA256 using the materials master key and domain-separated identity,
encoded Base64. It currently fetches the key via CONFIG_PATH, so arbitrary
`--config` callers must not assume equivalent key-path handling. Verify before
changing alternate-config support.

`validate_awg_options` checks option ranges, four disjoint H intervals, unsigned
16-bit numeric/range fields, decoded 32-byte header key and S1-S4 >=12 with
header protection. Access shares validation but requires explicit base fields
and permits optional v3 defaults. Pair validators recompute model parameters,
require both UCI interfaces/peers, matching opposite public keys, listener
port and initiator endpoint. They do not prove live negotiation or resistance
to traffic classification.

Babel runs only on infrastructure AWG interfaces. `generate_network.py#build_babeld_text`
emits router neighbors with split horizon; redistribute LAN and Access, deny
other local and remaining redistribution. Linux EXIT config from
`generate_server_runtime.py#build_server_babeld_conf` allows installation,
redistributes awg-node and ipip-exit and denies other local routes.
`stable_model.py#stable_babel_intervals` derives hello 2-4 s and update 8-14 s
per local node/interface. Neither Access client tunnels nor IPIP payload
participate as Babel neighbors. Route presence never authorizes ACL access.

## Packet paths and failure boundary

Ordinary internal hop: outer IP + UDP + AWG + original IP.
EXIT hop: outer IP + UDP + AWG + IPIP IPv4 + original IPv4. AWG framing is
removed and recreated at each hop; IPIP persists to the selected EXIT.
Babel selects transport path to receiver, policy selects receiver itself.
`TUNNEL_MTU=1400`, `IPIP_DEFAULT_MTU=1380` reserve the 20-byte IPIP header;
these are static settings, not measured PMTU. Same-EXIT rerouting can retain
NAT endpoint; changed EXIT can break active connections. No route remains if
all alternatives fail; marker reachability does not imply internet service.

## Change and acceptance

Compare full graph and both endpoints after membership or ring-order changes.
Trace identities -> addresses/ports -> key reuse -> config -> SSH aliases ->
Babel/ACL -> renderer. Run mesh/EXIT pair validators and test collision cases.
On target mesh remove a link and observe alternate route and packet delivery.
Live convergence, PMTU and exhaustive executable allocator/options cases remain
unverified; see [COVERAGE](../COVERAGE.md).
