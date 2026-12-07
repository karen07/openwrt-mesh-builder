# Declarative model and artifact lifecycle

## Required source boundary

`config.json`, shared templates and generators are the desired state; generated
node trees are not independent config sources. No central runtime dependency.
Keep schema, typed ConfigData, generation, runtime and validators consistent.
Reject unsupported choices and layouts; do not silently migrate legacy formats.
Preserve reusable identity and customization; see [materials](materials.md).

## Model and schema

`config_io.py#load_json_config` parses unique_json_pairs, root object and
supported marker names; not full schema/secret validation.
`config_builder.py#build_config_data`, config_loaders and config_model load
typed routers, endpoints, EXIT allocation, routing, Access, DHCP, Wi-Fi, PPPoE,
ACLs, package policy and nonoverlapping networks. `config_schema.py` defines
known key sets, shapes and choices; `validate.py#main` explicitly checks full
schema and encrypted secrets. Model validation before cleanup is not the same
as complete artifact validation; a later schema error may leave regenerated
files. No claim that every malformed input fails before filesystem changes.

Root: ssh_key_dir, secrets_key_path, materials_key_path, openwrt_version,
packages, device_profiles, main_router, routers, mesh_hubs, exit_hubs,
exit_route. Device profiles map board+arch. main_router and mesh hub names
refer to configured routers. Router fields name, device_profile, subnet,
optional version/packages, exit_route, ACLs, Wi-Fi, PPPoE, dhcp_hosts, access.
Root access invalid. Mesh hub name/listen_ip/access_only; EXIT name/listen_ip/
exit_ip. Public EXIT can SNAT or MASQUERADE, reverse-only name has no listen_ip.
Publicly routed /24s not forbidden; operator must avoid foreign conflicts.
Example EGR01/EGR02, PUB01, REV01/REV02 cover three variants. Defaults, pools,
timers and sources live in tools/default.py. Relative imports inside tools;
root scripts import tools, internal CLI python -m tools.X.

## Normal generation (observed)

`generate_configs.py#main` resolves national registries unless skip/clean/
package update, loads model, rejects unsupported generated layouts, ensures
mandatory APK before changing generated trees, snapshots prior state, cleans,
creates router dirs from example, synchronizes packages/common files, calls
tools/generate.py, ensures SSH keys, validates artifacts and reports unmanaged
files. `generate.py` assembles mesh/EXIT/Access, networkd/Babel/server rules,
router UCI/firewall/DHCP/bootstrap/OpenVPN and IP lists. Compare final bytes
and modes to prior state, including authorized_keys; intermediate cleanup
writes are not intended report changes. Not one transaction across mesh;
inspect actual diff on error.

`network_part`, `firewall_part`, `dhcp_part`, `exit_route` fully generated.
`99-firstboot-custom` preserves user part and customization() before
FIREWALL_MARKER; known generated subnet/hostname/Wi-Fi/PPPoE/DoH settings
removed/rebuilt; tail replaced. Missing marker aborts, potentially after
other changes. `sync_rules.py`, `managed_blocks.py`, `file_ops.py` implement
merge/copy; copy_dir removes destination-only files. show_unmanaged and
show_unmanaged_collect report same ownership boundary. generated_files/layout
own paths. Runtime UCI never updates source automatically.

## Standalone modes and material retention

`--clean`: clean_generated.py validates old EXIT UCI layout (named main,
EXIT definitions, valid device modes, no legacy sections), unsupported files
and symlink roots/material paths; plans retained data before replacement.
Unknown node dirs abort; explicitly archive before removing. Retain minimal
encrypted private_key network_part and server PrivateKey configs, OpenVPN CA
key/cert/serial, server cert/key and active client profiles; bootstrap user
part. Delete other derived files, including arbitrary extras in node trees.
External SSH/master keys, config, templates, local package cache and monitoring
history untouched. Clean alone not deployable; run normal generation next.
Per-root replacement is not global transaction. No automatic legacy conversion.

`--update-packages` clears common APK cache and per-router APK copies, then
fetches/distributes current releases; failure no rollback. Normal generation
reuses nonempty cached APKs and downloads missing. `sync_router_packages`
normalizes names and removes indexes/extras in managed package dirs. Root
packages are plain names, router packages +/- overrides (`package_model.py`);
required managed packages cannot be removed. Effective version per router
selects version+architecture cache; SNAPSHOT supported subject to availability.
--clean and --update-packages standalone, reject combinations with generation
flags. --force infrastructure keys only, --details expands unmanaged report;
--skip-direct-downloads skips country/ASN and national zone retrieval, not APK.

## Cleanup atomicity and validation order

`clean_generated.py#staging_directory` materializes the complete retained
file plan into a sibling .owmb-clean-stage-\* directory with preserved modes.
`replace_with_stage` renames an existing root to .owmb-clean-backup-\*, installs
the stage, restores backup on the install rename exception, then removes
backup. This is per-root exception recovery, not crash-safe or multi-node
transaction. Malformed old UCI is rejected before clean; supported sections
are named main state, EXIT definitions and anonymous devices, with strict
option/list syntax. Do not silently rewrite old layout files. Retention of
private material validates encrypted marker shape; cryptographic/key-pair
validation comes later. `sync_rules.py#merge_after_mark` keeps destination
through marker and replaces tail; `write_text_if_changed` replaces from a
same-directory temporary file, retaining previous mode if present. Directory
copy prunes destination-only children. These are distinct from clean's
whole-root stage.

`validate.py#main` order: full known-key/encrypted-secret/model/package checks,
external tool availability, generated files/OpenVPN UCI, network parse,
subnet/address/link-local checks, OpenVPN certs, tunnel keys/endpoints and
server conf/env/ipsets, mesh/EXIT/Access correspondence and policy rules,
firewall, Babel, local ports. Validators fail at first error, not collect all
failures; a successful model check does not imply these later checks passed.
`--skip-direct-downloads` returns empty dynamic direct, not static-only direct;
see [firewall](firewall.md). Do not advertise skipped data as a fully usable
server guard configuration.

## First boot and runtime handoff

`routers/example/files/etc/uci-defaults/99-firstboot-custom` appends and removes
network_part/dhcp_part/firewall_part. Creates doh user/group 4453, sets
noresolv=1, filter_aaaa=1 and initial 127.0.0.1#5060 upstream, configures
https-dns-proxy user/group, applies deploy_version to release/banner, sets
log_size=10240, MSK-3 / Europe/Moscow, deletes uhttpd HTTPS listener, disables
wan6 autostart and WAN DHCP Client Identifier, patches procd respawn to
3600 30 0, executes firstboot-maximize-wifi.uc through UCI batch, invokes
customization(), commits UCI. This is a first-boot script, not a transactional
migration of live UCI. See DNS and Access owners for runtime behavior.
Required packages in default.py and package_model.py must remain available;
per-router overrides cannot remove them. Generated UCI files babeld,
exit_route, dns_failover, update_ipsets, ping_reboot are runtime contracts.

## Firmware and target validation

OpenWrt >=25.12 apk ImageBuilder; board/arch and effective version determine
artifacts. build_router_images.py builds independent node images (parallel
jobs), upgrade_routers.py selects sysupgrade image by effective version and
Git hash (default current), copies then confirms clean sysupgrade -n. No live
LuCI import. Router order in [operations](operations.md). Actual target
compatibility must be checked; 6 GHz example not physical hardware proof.

`validate.py#main` checks full schema/secrets/model/package policy, required
files/OpenVPN UCI, network parse and subnet/address isolation, certs/key
correspondence, endpoints/server env/ipsets/tunnel pairs/Access and IPIP rule
objects, firewall, Babel, local ports. Requires wg and openssl, including when invoked by generation with
--skip-direct-downloads. Generated artifact consistency not firmware/packet
behavior. `validate_*` modules and actual template consumers are required
anchors for any model change.

## Package, build, upgrade and validator failure paths (observed)

`generate_configs.py#ensure_release_packages` deduplicates version/board/arch;
uses release v<version>/<package>_v<version>_<arch>_<target>_<subtarget>.apk,
reuses nonempty cached simple package names. Download helper curl -fL retries
3, connects within 15 s, default max-time 900 s, writes sibling .tmp, rejects
empty, renames on success; failed download removes staging, no checksum check
here. `packages.py#read_apk_metadata` tries apk adbdump then manifest and
requires name/version/arch; accepts expected arch or noarch. Copy canonical
name-version.apk only after metadata map is built; duplicate canonical names,
empty source and legacy .ipk fail. Remove package indexes and destination
extras. Root package entries unique plain names; router +/- overrides applied
in order: add present no-op, remove missing or required fails. Required Access
packages derive from configured protocol. See `package_model.py`.

`build_router_images.py#imagebuilder_spec` cache key version/target/subtarget,
Linux-x86_64 tar.zst; cached nonempty regular archive reused, zero bytes removed.
No checksum verification in this path. Each router gets separate build dir,
replaces staged files/packages, decrypts files and asserts no marker names,
writes deploy_version (version/git/time), runs make image with PROFILE,
PACKAGES, FILES. Factory/sysupgrade candidates matched by configured version
prefix and target/subtarget/profile marker (supports snapshot revision);
reject duplicate type and zero candidates. Output slug_version_git_time_type.bin.
Successful build removes all router-local openwrt-imagebuilder-\* directories;
failure before cleanup may leave plaintext stage/build artifacts. Do not share
those directories. Parallel failures reported per router, successful outputs
retained. No local rollback of copied images.
`upgrade_routers.py#find_image_for_router` requires exactly one sysupgrade image
for router/effective version/git; does not choose newest among ambiguous files.
Copies first; failures per router do not prevent confirmation for others.
Requires explicit yes, then starts detached setsid shell, sleeps 30 seconds,
runs sysupgrade -n, discards output. Start summary is submission only, not
firmware validation/reboot success. Check independent access and version after
upgrade; no automatic retry or rollback.

`sync_rules.py#sync_router` directory-copy, individual-file-copy, then marker
merge; initial copy only for absent node directory. Existing prefix through
FIREWALL_MARKER retained, suffix sourced from example. Missing source or marker
aborts; no global transaction. Expected exact files and allowed managed dirs
are derived in generated_files; OpenVPN UCI/CA/profiles conditional on group,
Linux server files conditional on oriented aliases. Managed-block comparison
decrypts marker-bearing text for equality, consumes expected UCI blocks as
a multiset (one occurrence each) and reports original stored text; duplicate
or modified blocks remain unmanaged. The reporting path uses generated
expected names and managed dir exclusions, not a second configuration source.
Change report hashes file bytes/modes or symlink target before/after; its
finally runs even on failed generation, so output may describe partial changes.
`copy_file_if_changed` compares bytes only, so mode-only drift is not repaired
by that helper. `validate_router_files`
rejects duplicate interfaces and duplicate peer descriptions for Access,
checks exact Babel interface names and server redistribution lines (not full
routing semantics). `validate_context` requires configured MTU equality or
absence when disabled. `validate_runtime_files.py#validate_server_env` rebuilds
expected file bodies and env keys; ipset validator checks exact file set,
nonempty text and runtime UCI equality; it does not compare the contents
of main/direct across nodes or verify all prefix semantics. Without online country mapping,
provider_domain syntax/order/uniqueness across routers is checked, not external
registry completeness. `validate.py` has --config and -v, not a separate
--skip-direct-downloads switch; that switch belongs to generate_configs.py.
Passing model/schema/artifact checks does not certify external runtime tools.

## Configuration coverage and acceptance

`check_config_coverage.py` uses CONFIG_OBJECT_KEYS, CONFIG_FIELD_CHOICES,
CONFIG_FIELD_CONDITIONS from schema. Default config.json or repeated --config.
Expand array/map paths recursively; null not counted. Repeated paths cover
each finite choice, singleton one valid choice; global exit conditional field
excluded for AUTO/DIRECT. If any relevant example requires the conditional
field, every relevant example must supply a non-null value. An inapplicable
object containing the conditional field is invalid. Choice types are checked
before normalization (booleans are not integers).
Exit 0 complete, 1 missing, 2 invalid key/choice/shape;
loader handles parse errors. No model build/input mutation/key generation.
119/119 schema coverage is not branch/combinatorial/runtime coverage.

New field: trace raw keys, shape, typed default/override, generators,
template consumers, validators, cleanup if material, README. Verify negative
input, inheritance, repeat generation, key/custom preservation, actual
firstboot/image. No synthetic fixtures just for score. Full generation, firmware and target execution remain separate acceptance
checks in COVERAGE.
