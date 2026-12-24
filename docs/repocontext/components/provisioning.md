# Declarative model and artifact lifecycle

## Required source boundary

`config.json`, shared templates and generators are the desired state; generated
node trees are not independent config sources. No central runtime dependency.
Keep schema, typed ConfigData, generation, runtime and validators consistent.
One repository has one config.json; all standard CLI entrypoints use it.
No alternate configuration CLI option, including coverage and topology.
Migration reads the explicit source repository config.json. Acceptance: all
former entrypoints reject alternate-config options and default behavior holds.
Only current formats are supported. Validate current source and retained material;
regenerate disposable outputs without inspecting historical layout names.
Preserve reusable identity and customization; see [materials](materials.md).
Track successful generated node trees in private Git, not public Git.
Versioning these outputs does not make them an independent source of truth.
The shared .gitignore must not exclude generated/ or either package branch.
ImageBuilder download caches are ignored. Downloaded and local APKs and
APK copies inside generated router trees are versioned in private Git.
Neither package branch is synchronized to public. Local APKs are persistent
inputs. ImageBuilder staging trees are ignored and may contain decrypted
material after a failed build; check for leftovers before committing.

## Model and schema

`config_io.py#load_json_config` parses unique_json_pairs, root object and
supported marker names; not full schema/secret validation. Only key lookup
for explicit editing permits plaintext markers (see materials).
`config_builder.py#build_config_data`, config_loaders and config_model load
typed routers, endpoints, EXIT allocation, routing, Access, DHCP, Wi-Fi, PPPoE,
ACLs, package policy and nonoverlapping networks. `config_schema.py` defines
known key sets, shapes and choices. The model builder checks the current
schema before constructing the model, including unknown fields at all covered
levels. Access group names are checked against reserved stock network names;
see [access](access.md). `validate.py#main` also checks encrypted secrets and
generated files.
Model validation before replacement is not complete artifact validation; later
material or artifact errors may leave regenerated files.

Root: layout_version (integer 2), ssh_key_dir, secrets_key_path, materials_key_path, openwrt_version,
packages, device_profiles, main_router, routers, mesh_hubs, exit_hubs,
exit_route. Device profiles map board+arch. main_router and mesh hub names
refer to configured routers. Router fields name, device_profile, subnet,
optional public_endpoint, version/packages, exit_route, ACLs, Wi-Fi, PPPoE,
dhcp_hosts, access. Root access invalid. Mesh hub entry is only name and must
refer to a router with public_endpoint; Access also requires that endpoint.
EXIT name/listen_ip/exit_ip. Public EXIT can SNAT or MASQUERADE, reverse-only name has no listen_ip.
Publicly routed /24s not forbidden; operator must avoid foreign conflicts.
Example EGR01/EGR02, PUB01, REV01/REV02 cover three variants. Defaults, pools,
timers and sources live in tools/default.py. Relative imports inside tools,
except the directly executable `tools/check_config_coverage.py`, which inserts
the project root and imports the `tools` package; scripts/ entrypoints import
tools from project root, internal CLI python -m tools.X.

Duplicate identities and addresses are rejected: device-profile names, router
names and their lowercased directory names, router subnets, public endpoints,
mesh-hub names and EXIT-hub names, their lowercased directory names and
`listen_ip` values. `config_schema.py` requires `ssh_key_dir`,
`secrets_key_path` and `materials_key_path` explicitly and normalizes
`openwrt_version`; `config_builder.py` requires `main_router` to name an
existing router. Derived names come from the model: `slug` is the lowercased
router name, the SSH host is `router_<slug>`, the hostname is `OpenWrt_<name>`
and the LAN address is `<subnet prefix>.1/24`. Every schema, loader, builder
and package rejection goes through `process.py#die`, which prints `ERROR:` on
stderr and exits 1. `check_config_coverage.py` resolves `config.json` from the
script location, while `default.py#CONFIG_PATH` is working-directory relative
for the other entrypoints.

## Normal generation (observed)

`scripts/generate_configs.py#main` resolves national registries unless skip or
package update, loads one `ConfigData`, resolves mandatory APK downloads before
replacing the generated tree, snapshots the entire generated tree for reporting,
rejects a symlinked generated root, removes `generated/`, copies router
`templates/router/` and synchronizes packages. Calls `tools/generate.py#main`
with the already built model; `ensure_server_layout` copies `templates/server/`
into each new server directory. Generation writes mesh/EXIT/Access, networkd,
Babel, server rules, router UCI/firewall/DHCP/bootstrap/OpenVPN and IP lists.
Ensures SSH keys, validates generated artifacts. SSH key and validator CLIs
independently load the model. Report compares final bytes/modes of all generated files with the previous
snapshot even on failure, including files of removed nodes. It does not merge
or recover the old generated tree. A failure
can leave partial outputs; do not deploy after failed generation.

`network_part`, `firewall_part`, `dhcp_part`, `exit_route` are fully generated.
`generated/routers/<slug>` and `generated/servers/<slug>` are disposable;
`materials/`, `custom/<slug>/custom.sh`, config, templates, external SSH/master
keys, package cache, images and monitoring history are independent. Keep
all configured SSH/master-key paths outside the repository. Validate them
before downloads or removal of generated/. See [materials](materials.md).
Before generation, reject old interface-material directories for configured
routers and servers, and any existing material path not expected from the
current configuration; see [materials](materials.md) for the split layout,
closure validation and explicit micro-migration. Missing expected keys are
generated. No automatic material pruning. `--force` rotates infrastructure
private keys, not Access.
`--skip-direct-downloads` skips country/ASN and national zone retrieval, not APK.
Normal generation has no legacy merge, cleanup-only or unmanaged scan mode.

`ensure_server_layout` copies the server template, creates `etc`,
`etc/amnezia/amneziawg`, `etc/ipsets` and `etc/systemd/system`, and copies the
shared `templates/router/files/etc/scripts/update-ipsets.sh` into each server's
`etc/scripts/`, failing when that source is missing. The router crontab
`templates/router/files/etc/crontabs/root` schedules
`/etc/scripts/update-ipsets.sh` daily at 04:00. Per-file `Updating` and
`Removing` logs are muted during generation through
`change_report.py#mute_intermediate_changes`, so only the final net report is
printed.

## Package update and explicit migration

Both `packages/cache/` (downloaded) and `packages/local/` (operator-owned)
use `<version>/<board>/<arch>/`. Local APKs are optional, read-only inputs.
Validate APK metadata and architecture; reject duplicate package names in
one source, prefer local by metadata name regardless of version, and skip
release downloads for locally supplied names. The selected APKs populate
`generated/routers/<slug>/packages/` using canonical name-version filenames.
Config package selection is unchanged; local availability is not an install
request. Reject old/unclassified entries at the package root before cleanup;
operators explicitly move their own APKs to local and discard old downloads.
`--update-packages` clears only the cache and generated router APK directories,
then fetches/distributes releases and local APKs; failure no rollback. Normal
generation reuses nonempty cached APKs and downloads missing. Private sanitize
preserves local APKs, removes cache, rejects unclassified package root entries.
Restore committed cache with `git restore packages/cache/` before generation
if it was removed and the path was committed. Missing cached APKs are still
downloaded automatically. Explicit refresh changes versioned cache bytes.
Root package names and router +/- overrides are unchanged (`package_model.py`).
Required packages cannot be removed. SNAPSHOT supported subject to availability.

`scripts/migrate_layout.py SOURCE DESTINATION` is the only explicit v1 reader.
Destination must not exist and must be outside source after symlink resolution. It converts endpoint and
mesh role, reads existing WG/AWG client addresses and OpenVPN certificate CNs
(or reconstructs the former positional values when absent), derives previous
individual Access AWG defaults with the existing master key, copies available
encrypted tunnel material and PKI into named paths, preserves external key locations
and rejects internal key locations in either source or destination before
reading old material. Relative external paths are anchored to the old root;
absolute and home-relative spellings are retained. The operator must manually
move any old internal keys outside the repository and adjust v1 config before
migration. It extracts the user part of the old bootstrap
into custom.sh. If v1 has a packages directory, copy its entire regular tree
into packages/cache in the overlay, retaining bytes and relative paths.
Reject symlinks, special files and non-directory package roots. No package
classification: the operator must move owned APKs to packages/local before
cache refresh or sanitize. Missing packages is valid; no local tree is
created automatically. The comparison tool checks generated APK copies, not
the disposable cache. Builds the model before writing; creates a temporary overlay
and renames it into place on success. No mutation of source or generation of
new cryptographic keys/certificates during migration. Missing old artifacts
can be skipped; a real migration must verify expected material inventory and
compare client identities before generation. Old encrypted markers and
custom script extraction are migration-only. New custom scripts are copied
byte-for-byte in normal generation. No automatic invocation of migration. Missing source profiles/keys can cause
subsequent generation to create different identity; the real migration
comparison is a required operator gate, not inferred from successful exit.

`--update-packages` requires `curl` and `apk` up front, is rejected together
with `--force` or `--skip-direct-downloads`, and returns before material-layout
validation, generation, SSH key and validator steps. `migrate_custom` aborts
unless the old script contains the `# Unique part up to this line` marker and a
`customization()` block; it strips only the exact v1 managed blocks (OpenVPN
babeld hotplug, PPPoE, Wi-Fi, subnet/name, DNS zone and DoH source) and writes
the migrated script with mode 0755. Migrated OpenVPN material is split into
`private.key` and `cert.pem`, and `store` writes every migrated file with mode
0600 and refuses an existing target. Private-key extraction from old UCI
depends on `uci.py#parse_uci_block`, which accepts only single-quoted `option`
and `list` lines and names an unnamed section after its type.

## Validation order and failure boundary

`validate.py#main` order: current schema/model, encrypted-secret/package checks,
external tool availability, generated files/OpenVPN UCI, network parse,
subnet/address/link-local checks, OpenVPN certs, tunnel keys/endpoints and
server conf/env/ipsets, mesh/EXIT/Access correspondence and policy rules,
firewall, Babel, local ports. Validators fail at first error, not collect all
failures; a successful model check does not imply these later checks passed.
`--skip-direct-downloads` returns empty dynamic direct, not static-only direct;
see [firewall](firewall.md). The ipset validator rejects an empty `direct.txt`,
so generation with this flag always ends in validation failure after
`generated/` was replaced; [COVERAGE](../COVERAGE.md) records it as an
existing validation issue. Do not advertise skipped data as a fully usable
server guard configuration.

`validate_context.py#validate_optional_ipip_mtu` requires the IPIP MTU to equal
`ipip_mtu_value()` or to be absent or empty when it is disabled.
`generated_files.py` requires the OpenVPN CCD directory to be 0755 and its
entries to be empty regular files with mode 0644. `file_ops.write` creates new
files through a 0600 temporary file and preserves the previous mode on update;
because `generated/` is replaced on every run, files produced by `write` are
0600 unless copied from a template or explicitly chmod'ed.

## First boot and runtime handoff

The native OpenWrt uci-defaults order is the only orchestrator:

- `templates/router/files/etc/uci-defaults/97-owmb-defaults` appends and removes
  network_part/dhcp_part/firewall_part. Creates doh user/group 4453, sets
  noresolv=1, filter_aaaa=1 and initial 127.0.0.1#5060 upstream, configures
  https-dns-proxy user/group, applies deploy_version to release/banner, sets
  log_size=10240, MSK-3 / Europe/Moscow, deletes uhttpd HTTPS listener, disables
  wan6 autostart and WAN DHCP Client Identifier, patches procd respawn to
  3600 30 0, executes firstboot-maximize-wifi.uc through UCI batch, commits UCI.
- `98-owmb-router` generated by `generate_router_misc.py#update_bootstrap`:
  LAN address, hostname, optional PPPoE, DoH source and DNS zone, Wi-Fi, commit.
- Optional `99-owmb-custom` copied from `custom/<slug>/custom.sh` with executable
  mode, unmodified bytes and no appended exit. Operator owns commands and
  return status; no wrapper function or generated intermediate script.

OpenVPN hotplug `/etc/hotplug.d/iface/99-babeld-openvpn` is built into the image
for routers with OpenVPN groups, not installed by a firstboot script.
Firstboot is not a transactional migration of live UCI. See DNS and Access
owners for runtime behavior. Required packages in default.py and package_model.py
must remain available; per-router overrides cannot remove them. Generated UCI
files babeld, exit_route, dns_failover, update_ipsets, ping_reboot are runtime
contracts.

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
objects, firewall, Babel, local ports. Server Babel is compared with the current
canonical generator output; server tree top-level entries are etc/root only.
Requires wg and openssl, including when invoked by generation with
--skip-direct-downloads. Generated artifact consistency not firmware/packet
behavior. `validate_*` modules and actual template consumers are required
anchors for any model change.

`build_router_images.py` validates each selected router's build inputs before
collecting ImageBuilders and defaults `-j/--jobs` to
`min(router_count, max(1, cpu_count))`. `upgrade_routers.py` accepts
`--result-dir`, `--remote-dir`, `--ssh-timeout` and `--scp-timeout`.
`git_utils.py#git_short` falls back to `unknown`, which then enters image names
and `deploy_version`.

## Package, build, upgrade and validator failure paths (observed)

`generate_configs.py#ensure_release_packages` deduplicates version/board/arch;
uses release v<version>/<package>_v<version>_<arch>_<target>_<subtarget>.apk,
reuses nonempty cached simple package names. Download helper curl -fL retries
3, connects within 15 s, default max-time 900 s, writes sibling .tmp, rejects
empty, renames on success; failed download removes staging, no checksum check
here. `packages.py#read_apk_metadata` uses only `apk adbdump --format json` and
reads name/version/arch from the package info object. Missing/invalid fields
or command failure abort; the callers accept expected arch or noarch.
`generate_configs.py#require_release_package_identity` also compares cached or
downloaded release metadata with the requested package name and expected arch
(or noarch); mismatch aborts before cache replacement and removes a failed
download staging file. Build each source
map by package name, reject duplicates or unexpected non-APK entries, ignore
known index files in local without changing them, remove cache indexes.
Copy canonical name-version.apk after merging maps (local overrides cache).
An empty combined repository fails. Remove destination extras. Root package entries unique plain names; router +/- overrides applied
in order: add present no-op, remove missing or required fails. Required Access
packages derive from configured protocol. See `package_model.py`.
`generated_files.py#validate_router_packages` checks each generated router
package directory for unexpected entries, archive metadata arch, duplicate
names and presence of `REQUIRED_RELEASE_PACKAGE_NAMES`; `validate.py#main`
invokes it before declaring generated artifacts valid.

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
Requires explicit yes or y, then starts detached setsid shell, sleeps 30
seconds, runs sysupgrade -n, discards output. Start summary is submission only, not
firmware validation/reboot success. Check independent access and version after
upgrade; no automatic retry or rollback.

Fresh template copy and complete output replacement make old managed-block
reconciliation unnecessary. `generated_files.py` validates required generated
files and the expected WG/OpenVPN client, OpenVPN CCD and server alias sets;
CA checks use
permanent material paths. Change report hashes file bytes/modes or symlink
target before/after for the entire generated tree, including removed nodes;
its finally runs on generation failure.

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
registry completeness. `validate.py` has -v, not a separate
--skip-direct-downloads switch; that switch belongs to generate_configs.py.
Passing model/schema/artifact checks does not certify external runtime tools.

## Configuration coverage and acceptance

`check_config_coverage.py` loads and validates the repository example with ConfigData,
then uses CONFIG_OBJECT_KEYS, CONFIG_FIELD_CHOICES,
CONFIG_FIELD_CONDITIONS from schema. The CLI reads the repository config.json.
Expand array/map paths recursively; null not counted. Repeated paths cover
each finite choice, singleton one valid choice; global exit conditional field
excluded for AUTO/DIRECT. If any relevant example requires the conditional
field, every relevant example must supply a non-null value. An inapplicable
object containing the conditional field is invalid. Choice types are checked
before normalization (booleans are not integers).
A second independent report covers router roles, EXIT types, all six Access
protocol/policy pairs, explicit/omitted overrides, Wi-Fi, PPPoE, DHCP, version
and package forms and ACL shapes/scopes. Demo: 120/120 schema, 50/50 selected
scenario examples; the top-level EXIT target is N/A in AUTO mode. Singleton
choices can be covered in other valid examples, not all in one object.
Exit 0 both complete, 1 missing, 2 invalid model/key/choice/shape. No input
mutation/key generation. Neither metric is exhaustive combinatorial, branch
or runtime coverage.

New field: trace raw keys, shape, typed default/override, generators,
template consumers, validators, material lifecycle, README. Verify negative
input, inheritance, repeat generation, key/custom preservation, actual
firstboot/image. No synthetic fixtures just for score. Full generation, firmware and target execution remain separate acceptance
checks in COVERAGE.
