# Topology, overlay and Babel

Required: one declarative L3 fabric, not an L2 broadcast domain. Routing and
access authorization are independent. The generator is not a runtime controller.

## Graph and identity

`config.json` defines routers, `mesh_hubs`, `exit_hubs` and access groups.
A public mesh hub accepts infrastructure connections; a leaf behind NAT
initiates connections to every public spine. An `access_only` hub accepts
user VPN connections but is not a transit spine. Public EXITs accept direct
connections from routers; EXITs can initiate reverse connections to public
spines. Public EXITs form a ring; reverse-only EXITs are excluded from that ring
and connect outward to every spine. A link is full-duplex regardless of initiation direction.
`tools/link_model.py#mesh_link_specs` builds leaf-spine links and the spine ring;
`ring_link_pairs` in `tools/stable_model.py` yields no self-loop and one edge for
a two-node ring. EXIT ring order follows global `exit_route.auto_exit`, filtered to public EXITs.
`link_model.py#exit_exit_link_pairs` is the canonical graph rule.
The graph is static after generation; no automatic peer discovery or hole punching.

Infrastructure /31 pairs come from `INFRA_LINK_POOL` (10.255.0.0/16), EXIT
marker and node pairs from 10.254.0.0/24 and 10.254.1.0/24. Names, ports,
IPv6 link-local addresses and AWG options are derived reproducibly from link
identities. LAN and Access /24 networks must not overlap these pools or each
other. LAN gateway is .1. Changing identities affects both endpoints, routing,
firewall, SSH aliases and diagnostics. Reordering an oriented ring can change
link identity; preserve key material for unchanged link identities. See [materials](materials.md).
`tools/link_model.py`, `net_model.py`, `stable_model.py`, `identifiers.py`,
`link_alias_model.py` and `tunnel_model.py` own the calculations; the validators
in `validate_network.py`, `validate_ports.py` and `validate_tunnel_files.py`
check output consistency and collisions.

## Packet and control planes

Underlay: provider IP/UDP, NAT, endpoint reachability. Infrastructure AWG
provides authenticated encrypted point-to-point transport. Babel distributes
permitted LAN/Access, service and EXIT marker/node routes across those links.
`generate_mesh.py` and `generate_exit.py` emit both ends, `generate_network.py`
emits router Babel/UCI, `generate_server_runtime.py#build_server_babeld_conf`
emits server Babel configuration. `stable_model.py#stable_babel_intervals`
derives hello 2-4 s and update 8-14 s by local node and interface.
Redistribution is filtered: a local route
is not automatically exported, and a route does not grant firewall access.

Ordinary internal packet: outer IP + UDP + AWG + original IP. EXIT packet:
outer IP + UDP + AWG + IPIP IPv4 header + original IPv4. AWG framing is
removed and recreated per hop; IPIP persists to the selected EXIT. Babel
selects the transport route, EXIT policy selects the endpoint. Independent
route reconvergence can preserve the selected NAT endpoint; a changed EXIT
can break sessions. `TUNNEL_MTU=1400`, `IPIP_DEFAULT_MTU=1380` in `default.py`
reserve 20 bytes for IPIP. These are fixed settings, not measured PMTU.

Failure: loss of underlay/neighbor withdraws routes, Babel recalculates over
remaining links. No path exists if all alternatives fail. Marker reachability
is not an internet health check. See [exit](exit.md), [firewall](firewall.md).

Acceptance: validate both sides' addresses, names, ports, key correspondence,
Babel filters and marker reachability; on a real mesh remove one link and
observe alternate route and packet delivery. Do not equate configuration
validation, a handshake or a marker route with successful end-to-end traffic.

## Allocation and change impact (observed)

- `config_loaders.py#load_mesh_hubs_and_access_endpoints` sorts real spines by
  name; `access_only` is retained in `access_endpoints`, not in `mesh_hubs`.
  An access-only router remains a leaf for infrastructure links. All endpoints
  need a unique nonempty IPv4 listen address within that collection.
- `link_model.py#mesh_link_specs` represents each pair as (listener, initiator).
  `exit_exit_link_pairs` instead uses (initiator, listener). Do not transpose
  the pair when deriving names, key lookup, ports or endpoint addresses.
- `stable_model.py#stable_unique_values` sorts keys, hashes key/purpose/attempt
  with BLAKE2s, takes modulo the inclusive range, retries collisions up to
  range size. `stable_unique_values_avoiding` additionally reserves values.
  Identical key sets are deterministic; adding/removing keys can change
  collision resolution for other keys. There is no persisted allocation map.
  Verify the full generated graph and both endpoints after topology changes.
- `net_model.py#generated_exit_announce_network` and
  `#generated_exit_node_network` allocate independently from sorted EXIT names;
  AUTO order does not affect their address allocation. The marker/IPIP endpoint
  is the second /31 address, the node address is the first of its own /31.
  `ipv4_to_link_local` encodes the four decimal octet strings in a fe80::/64
  literal; use that helper rather than independently formatting hex octets.
- `generate_network.py#build_babeld_text` emits only mesh/EXIT AWG interfaces as
  Babel neighbors, with split horizon. LAN and Access interfaces are explicitly
  redistributed; deny other local and remaining redistribution. Linux EXIT
  Babel allows installation, redistributes awg-node and ipip-exit and denies
  other local routes (`generate_server_runtime.py#build_server_babeld_conf`).
  Neither IPIP user payload nor Access client links run infrastructure Babel.

For a ring-order change compare link keys, /31s, ports, key reuse and both ends;
check generated aliases, topology rendering and `validate_mesh_pair_confs` /
`validate_exit_pair_confs`. A stable algorithm is not a promise of immutable
addresses after membership changes. Live reconvergence remains unverified.

## AWG wire-format correspondence (observed)

`awg_model.py#awg_for_infra_direction` uses one link key for shared S1-S4,
H1-H4 and HeaderProtectionKey, and ordered source/destination for Jc/Jmin/Jmax,
I1-I5 and timer ranges. `stable_awg_header_protection_key` is HMAC-SHA256 with
materials master key and a domain-separated link identity, encoded Base64;
this is not public hashing of a name alone. It currently uses `CONFIG_PATH`
when fetching the master key, so custom `--config` callers must not assume
all AWG key derivation follows the supplied path. Verify that path before
changing alternate-config support. `validate_awg_options` checks runtime
ranges, four nonoverlapping H intervals, unsigned 16-bit numeric/range fields,
32-byte decoded header key and minimum S1-S4 padding when enabled. Access
uses the same validation, with explicit required base fields and optional
v3 defaults. `validate_mesh_pair_confs` recomputes model addresses/parameters,
requires both UCI interfaces/peers, verifies opposite public keys and listener
port and the initiator's endpoint. It checks generated correspondence, not
live negotiation or resistance to traffic analysis.
