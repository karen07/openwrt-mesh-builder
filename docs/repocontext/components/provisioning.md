# Model, generation and ownership

Required: `config.json`, shared templates and generators are the desired state.
Generated node trees are not independent configuration sources. Host runtime
must not depend on a central generator. `ConfigData` is typed in `config_model.py`;
`config_io.py#load_json_config` and `config_builder.py#build_config_data`,
`config_loaders.py`, `config_schema.py` share strict schema with validators.
Reject duplicate JSON keys, unknown fields and unsupported choices at the
configuration validation boundary. See below for which entrypoints enforce it. Do not
silently change invalid modes; secret marker validation is separate. Defaults,
address pools and timer constants live in `tools/default.py`. Modules in tools
use relative imports; root scripts import tools; internal CLI `python -m tools.X`.

## Generation lifecycle

`generate_configs.py#main`: resolve country registry unless skip/clean/package
update; load/build model; reject unknown generated layout; ensure mandatory
APK before modifying generated trees; snapshot prior files; run clean; create
router dirs from example; synchronize APK and common files; call
`tools/generate.py#main`; ensure SSH keys; validate; report unmanaged files.
Compare final contents and permissions to original, including authorized_keys;
unchanged regeneration should not report intermediate cleanup writes.
`generate.py` assembles mesh/EXIT/Access, server firewall/networkd and Babel,
router network/firewall/DHCP/bootstrap/OpenVPN, IP lists. `validate.py` and
specialized validators check actual generated UCI, keys, ports, routes, files.
Not a transaction: failure can leave partially changed files; inspect git diff.

`network_part`, `firewall_part`, `dhcp_part`, `exit_route` fully generated;
manual changes there are discarded. `99-firstboot-custom` preserves user
part before `FIREWALL_MARKER` including `customization()`, replaces managed
part afterward. `sync_rules.py`, `managed_blocks.py`, `file_ops.py` own
copy/merge; `copy_dir` deletes destination-only files. Missing marker aborts,
not necessarily before other changes. `show_unmanaged_collect.py` and
`show_unmanaged.py` report the unmanaged boundary; keep aligned with sync.
`generated_files.py`, `layout.py` own paths. `generate_router_misc.py` handles
Wi-Fi/PPPoE/bootstrap and hotplug; `99-firstboot-custom` applies generated UCI,
`firstboot-maximize-wifi.uc` uses UCI and board metadata. Runtime services
operate on installed UCI, never update source model automatically.

`--clean` standalone: `clean_generated.py` retains necessary encrypted tunnel
private keys in router network_part and server AWG confs, Access CA/materials
and active client profiles, user bootstrap part. Refuses unknown node dirs
and symlink material paths. Removes other generated files (not arbitrary
custom data); does not touch example templates, external SSH master keys,
config or monitoring history. Result not deployable until regenerate.
`--update-packages` standalone clears common APK cache and per-router APK
copies then downloads current release assets; failed download has no rollback.
Ordinary generation reuses nonempty cached APKs and downloads missing ones.
`sync_router_packages` normalizes names, removes package indexes and extra
files in managed packages dirs. `--force` regenerates mesh/EXIT keys, preserves
Access; `--details` expands unmanaged report; `--skip-direct-downloads` skips
country/ASN dynamic lists and national DNS zones, not package resolution.

## Firmware and CLI

OpenWrt >=25.12 apk ImageBuilder; model device profile board/arch and optional
per-router release/package overrides select artifacts. `build_router_images.py`
builds firmware including generated files; `upgrade_routers.py` selects
images of current Git commit and uses `sysupgrade -n` (no live settings
preserved). Reconcile live LuCI changes into source first. Router selection,
SSH aliases and remote command behavior are in [operations](operations.md).

## Example model and validation boundaries

Root fields: ssh_key_dir, secrets_key_path, materials_key_path, openwrt_version,
packages, device_profiles, main_router, routers, mesh_hubs, exit_hubs,
exit_route. Device profiles map names to board and arch. `main_router` must
reference a configured router; hub names must reference routers. Router
entries include name, device_profile, subnet, optional version/packages,
exit_route, ACLs, Wi-Fi, PPPoE, dhcp_hosts and access. Root `access` is invalid.
Mesh hub fields name/listen_ip/access_only; EXIT name/listen_ip/exit_ip.
Public EXIT variants: listen_ip + exit_ip (SNAT), listen_ip only (MASQUERADE),
name only (reverse). Example EGR01/EGR02, PUB01, REV01/REV02 demonstrate these.
Router and group subnets are validated for overlap with service pools;
publicly routed /24s are not prohibited by the current model, so operators
must avoid external/foreign conflicts. Access AWG optional parameters, Wi-Fi
hardware compatibility and demo coverage are described in [access](access.md).
Schema key sets in `config_schema.py` are authoritative for accepted names.

## Schema coverage

`tools/check_config_coverage.py` uses `CONFIG_OBJECT_KEYS`,
`CONFIG_FIELD_CHOICES`, `CONFIG_FIELD_CONDITIONS` from config_schema, not
synthetic fixtures. Default config.json; repeated `--config` combines real
examples. Recursively expand array/map paths. Null not counted. Repeated
paths require every finite choice; singleton requires one valid choice;
conditional global exit field excluded for AUTO/DIRECT. Exit 0 complete,
1 missing, 2 unknown keys/invalid choice/shape (loader handles parse errors).
New object locations or enums require declaring schema entries. No model build,
input mutation or key generation; 119/119 schema coverage does not mean branch
coverage, all combinations or runtime correctness. Demo 6 GHz does not prove
hardware support, SNAPSHOT release availability is unverified, example
credentials are not real deployment secrets. CLI flags are not JSON fields.

Acceptance: verify normal/clean/package modes and negative config cases,
repeat generation without unintended key or customization changes, validate
artifact correspondence, image build and actual firstboot. See
[materials](materials.md), [server-deployment](server-deployment.md).

## Validation boundary and failure diagnosis (observed)

`config_io.py#load_json_config` parses with `unique_json_pairs`, requires a
root object and recursively rejects unsupported marker names. It does NOT
perform full schema/secret/semantic validation. `config_builder.py#build_config_data`
loads typed routers, endpoints and EXIT allocation, default and router policies,
Access, DHCP, Wi-Fi, PPPoE, ACLs, package policy and nonoverlapping networks.
Some nested keys are checked in loaders, but this is not equivalent to
`config_schema.py#validate_config_known_keys`. `validate.py#main` explicitly
calls the latter and encrypted secret checks before artifact validation.
`generate_configs.py#main` builds the model before cleanup and calls artifact
validation later; a schema error detected only at the latter stage may leave
regenerated output. Do not advertise every malformed input as rejected before
any filesystem changes. Read the actual caller when adding a schema field.

`--clean` and `--update-packages` reject combinations with generation flags.
Normal generation fetches national domains before model load and checks APK
availability before touching generated trees. `clean_generated.py` validates
old EXIT UCI layout (one named main state, EXIT definitions, valid device
modes; no legacy sections), rejects unsupported old files and symlinked
roots, plans retained material across routers and EXITs before replacement.
Per-root staging/replacement is not one transaction across the entire mesh.
No automatic legacy conversion. Unknown dirs require deliberate archiving.

`validate.py#main` checks in order: config keys/secrets/model/package policy,
required generated files and OpenVPN UCI, network parse and subnet/address
isolation, certs and key correspondence, endpoints/server env/ipsets/tunnel
pairs/Access and IPIP rule objects, firewall, Babel, local ports. `wg` and
`openssl` required; a validation pass is generated artifact consistency, not
firmware or packet forwarding. `--skip-direct-downloads` still needs those
checks and mandatory APK resolution. Use schema coverage separately.

Change scenario: for a new field identify raw key sets, shape and choice
validation, typed default/override, generators and template consumers, clean
retention if material, validation and README example. Verify invalid input,
inheritance, normal generation, repeat generation and corresponding runtime
behavior. Do not add a dummy fixture merely to satisfy the coverage counter.
