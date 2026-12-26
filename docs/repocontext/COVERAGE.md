# Coverage and evidence

Historical scope: v2 layout transition and public configuration example, with v1 archive
`openwrt-mesh-builder.tar(3).gz` as source baseline and the first v2 candidate
as the immediate change baseline. The agreed transition is the authority for
changed layout, Access identity and material lifecycle. Do not interpret
snapshot hashes or example coverage as proof of all code paths.

## Status before the OpenVPN authorization change

- Source inventory: 129/129 paths, ten primary owners, no duplicate ownership.
- Architecture documentation: v2 contract synchronization by source comparison
  and targeted inspection. Old layout descriptions removed from current owners;
  the explicit migration tool is the only owner of v1 conversion behavior.
- Freshness: 129/129 current source hashes verified after operator formatting.
  Seven Python files changed only in formatting; historical owner evidence
  baselines remain separate. Full independent semantic revalidation,
  including unchanged cross-owner dependencies, is outstanding.
- Verification: synthetic host-side tests and operator migration/generation
  comparison for 21 routers and two EXITs; see the latest section below.
  No router firmware execution, live clients, VPS deployment or packet tests.

| Owner | Scope reviewed in this transition | Remaining acceptance |
| --- | --- | --- |
| [Topology](components/topology.md) | Public endpoint vs mesh role, key paths, retained graph/name algorithms | Live Babel convergence, collisions, PMTU |
| [EXIT](components/exit.md) | Persistent transport key paths and orientation | Fail-open/closed modes, live IPIP/route changes |
| [Access](components/access.md) | Explicit IP/CN, six protocol/policy pairs, profile and PKI paths | Actual VPN clients, ACL enforcement, certificate revocation |
| [Firewall](components/firewall.md) | Retained predicates and removal of marker checks | fw4/netfilter transitions and shared-host guard behavior |
| [DNS](components/dns.md) | Byte-identical failover script; retained respawn patch and new firstboot source | Real procd/DoH, provider recovery and UCI state |
| [Provisioning](components/provisioning.md) | Schema, generation layout, migration, firstboot, coverage checker | Native APK/ImageBuilder, actual upgrade, remaining migration checks |
| [Deployment](components/server-deployment.md) | Entry point paths and fresh template copy | Live systemd/SSH deploy/redeploy/undeploy |
| [Materials](components/materials.md) | Central storage, encrypted marker reuse, CA exclusion | Real key lifecycle and partial material failure; scoped redaction tested |
| [Monitoring](components/monitoring.md) | Entry point and Grafana path adaptations | Actual counters, SSH/SQLite collection and Grafana UI |
| [Operations](components/operations.md) | Operator script paths and retained consumers | Real SSH, watchdog, link measurement and browser |

## Historical checks on earlier v2 candidate

- `python -B tools/check_config_coverage.py`: 120/120 schema entries, zero
  missing; 50/50 representative scenario entries, zero missing. The global
  EXIT target is inapplicable to the selected AUTO default. A temporary second
  valid example with an explicit global EXIT target gives 121/121 combined
  schema coverage and 50/50 scenario coverage. This is not exhaustive input,
  branch, combination or runtime coverage.
- Typed `ConfigData` before and after the two explicit AWG boolean additions
  compares equal. Previous example returns missing-coverage status 1. Eleven
  invalid inputs rejected with status 2: old layout, old mesh flag, old user
  format, duplicate IP, reserved IP, duplicate CN, reserved CN, missing mesh
  endpoint, missing Access endpoint, missing individual AWG field, nonboolean
  AWG flag. Reordered users and removed users retain their remaining IP/CN
  mappings in the typed model. Temporary inputs not retained in the public repo.
- Offline synthetic generation twice: 9 routers, 5 EXITs; both artifact
  validation passes (`tools.validate.main(country_domains={})`). First attempt
  before correction found distinct ciphertext representations in 70 generated
  files despite unchanged permanent material. The new material cache now
  remembers the marker at encryption time as well as decryption time. On a
  new isolated fixture after correction, 159 permanent files and all 472
  generated files are byte-identical across full regeneration; no generated
  `ca.key`. Test harness recreated router templates and removed generated trees
  directly, used actual OpenSSL PKI, an X25519 implementation in place of `wg`,
  synthetic authorized_keys and test direct IP set content. No real APK,
  external registry, SSH or remote deployment. These substitutions limit the
  result to offline generation and artifact validators, not end-to-end CLI
  package acquisition or target behavior.
- Explicit `scripts/migrate_layout.py SOURCE DESTINATION` on the previously
  generated synthetic v1 fixture produced 159 permanent files in a new
  overlay. Source tree SHA-256 inventory unchanged. Real private keys and
  private config were not supplied; full operator acceptance remains open.
- Python AST parse: 94 files; JSON parse: 5 files; BusyBox ash syntax: 10
  source shell entrypoints and 19 generated firstboot/hotplug files. Source
  Python/shell lines checked at 100 characters. 68 Python symbol anchors and
  local Markdown links checked. Owner partition checked against actual source
  inventory. Original `dns-failover.sh` exactly equals the v2 template bytes.
- `format.py`, black, ruff, shfmt and ShellCheck unavailable in the supplied
  archive/environment; no claim that the full format gate has passed.

## RepoContext 0.7.0 scoped review

Baseline: supplied openwrt-mesh-builder-v2-final.tar.gz; no implementation
changes in this documentation overlay. Approved transition MD and operator
policy in CONTEXT are the scope. Earlier executed checks above are historical
records, not reruns in this review.

- Static template comparison: v1 routers/example and servers/example map to
  templates/router and templates/server. All 22 shared files are byte-identical;
  the only removed/added path is 99-firstboot-custom -> 97-owmb-defaults.
- UNACCEPTABLE_RISK (provisioning/materials): permanent key paths under
  generated/ can be deleted by normal generation. The schema accepts them.
  A simple path rejection before removal is sufficient; no transaction needed.
  Executed a model-only test assigning generated/test-key-path to each field
  in turn: all three were accepted. No deletion or key generation was executed.
- DEFECT (materials): existing private-key parse diagnostics can print raw
  material. See the materials owner. Not a new v2 regression; no source fix.
- OVERENGINEERING (provisioning): `generate_access.py#build_access_state`
  accumulates managed_names, returned to the unused \_access_names in
  `generate.py#main`. The same unused return existed in v1; removal is a
  cleanup candidate, not a new v2 regression. No new abstraction required.
- ACCEPTED_RISK: manual repair/clean redeploy is preferable to transactional
  recovery of disposable outputs; already established flows can retain their
  earlier EXIT decision. Neither implies missing key protection is acceptable.
- UNKNOWN_RISK: real migration identity, actual firstboot/target behavior,
  and external-tool checks still lack fresh execution evidence. Do not infer
  success from the synthetic fixture or this documentation update.

Fresh checks on this exact source snapshot: configuration checker 120/120
and 50/50; all 129 manifest file hashes and fingerprint match, with a unique
owner for every listed path; 94 Python AST parses, 5 JSON parses, 82 local
Markdown links, 4 private script sh -n checks; clear-known-hosts.sh identical
to the supplied v1 script. Original format.py stopped on seven missing tools
(black, mdformat, prettier, ruff, shellcheck, shfmt, yamlfmt). Its file type
classifier found no mismatches; line lengths and changed documentation byte
checks passed. This is not a full formatting or runtime pass.

This review is PARTIAL. The scope was layout, material paths, generation,
firstboot, migration and runtime template comparison. Other subsystems were
not independently re-reviewed. Retain all prior owner evidence baselines.
The destructive-path finding is addressed by the follow-up below. Remaining
findings require scope decisions and real migration/format verification.

## Evidence boundaries and retained risks

Previous v1 reviews recorded graph allocation, shared-host ownership guards,
SQLite history import, dashboard SQL and offline artifact validation. Those
checks are historical evidence, not execution on this v2 snapshot. The
manifest retains prior owner baselines rather than silently marking every
claim revalidated. Remaining concerns at that baseline included malformed private-key diagnostics
and missing master keys (fixed in the follow-up below), nontransactional
regeneration and live deployment failure. See the relevant owners.

This scope does not authorize unrelated cleanup or new runtime algorithms.
The current docs describe intended invariants and observed v2 source; unknown
live behavior remains unknown. Review affected owners and their dependency
closure for subsequent changes. Use Access -> materials/provisioning/firewall
-> monitoring/deployment to trace identity or subnet changes; EXIT ->
topology/firewall/DNS/provisioning for failover; provisioning -> materials and
all generated consumers for layout and firstboot. These are same-session
static navigation checks, not independent cold starts.

## External key path follow-up (RepoContext 0.7.0)

Required by operator: configured master keys and SSH key directory must be
external to the repository. Only the path safety change is implemented.
`tools/config_io.py`, `scripts/generate_configs.py`, `scripts/migrate_layout.py`
are changed; no runtime template or packet-path change. Prior key locations
inside the old repo must be moved manually and v1 config updated before
migration; relative external paths are anchored to the old root.

Executed on isolated temporary directories with synthetic data:

- 54 checks of configured key paths, including absolute/relative paths,
  env expansion, home expansion, symlinks, parent traversal, generation CLI
  and standalone master-key path resolution. Rejected paths preserve the
  sentinel in generated/; no external keys or network operations involved.
- Migrator: three internal-key path rejections without destination creation;
  one successful conversion of the v1 example with test-only master key and
  no generated materials. External relative paths resolve to their original
  locations; source config unchanged. Not a real material migration test.
- Additional alternate-config CLI test: an unsafe default config.json is
  rejected before generated/ deletion even when --config selects a safe file.
- `python -B tools/check_config_coverage.py`: 120/120 and 50/50.

At this historical baseline five findings remained open. They are addressed
in the next follow-up. No full code review or runtime test is claimed.
Historical per-owner review baselines are not advanced.

## Approved simplification and key safety follow-up

Baseline: openwrt-mesh-builder-v2-external-keys.tar.gz. Operator approved
redacted private-key diagnostics, no master creation on decrypt, removal of
the alternate-config CLI option everywhere, removal of the unused Access
return value and resolved migrator destination containment. The availability
target and operational policy are now explicit in CONTEXT. No packet-path,
firstboot, template or config.json changes. Internal config-path parameters
remain for explicit migration and testing; standard CLI uses config.json.

Executed on this candidate using temporary synthetic fixtures:

- Both encrypted marker types: round-trip encryption/decryption, reuse of
  existing key, missing-key failure without parent creation, wrong-key
  failure without overwriting the key.
- Three diagnostic redaction checks: invalid WG input, malformed tunnel line,
  and underlying exception containing a test-only marker.
- Access empty-state result contains exactly two maps; sole caller updated
  by inspection. Full generation not rerun on this candidate.
- Migrator rejects nested destination, symlinked ancestor and dangling final
  symlink. Repeated 54 external path checks, three internal-key migration
  rejections and one valid external path conversion using the v1 example.
- Fifteen entrypoints: help no longer advertises alternate config and explicit
  option is rejected; 30 checks. Both topology renderers produce output from
  the repository example (2D HTML/SVG and 3D HTML).
- Configuration coverage: 120/120 schema, 50/50 representative scenarios.

All five scoped findings are addressed and targeted tests passed. No measured
99.9% availability is claimed. Full format.py still stops at seven missing
formatters/linters. Full generation, actual private migration, target runtime
and complete semantic audit remain unverified on this snapshot. Historical
owner evidence baselines are preserved; affected owners remain PARTIAL.

## Operator migration and formatting follow-up

Operator log on the reviewed v2 candidate: public example coverage 120/120
and 50/50; explicit private migration, package acquisition, generation, SSH
preparation and artifact validation completed successfully for 21 routers
and two EXIT servers. `check_migration.py` reported 1203 OK, 23 DIFF and
21 REVIEW. All DIFF paths are `ipsets/direct.txt`; external list changes
are a plausible explanation, not yet verified by content comparison.
All REVIEW entries concern firstboot splitting and remain pending manual
review. Three external key paths were SHARED; no historical key snapshot
was available. No live deployment is established by this log.

Current source baseline: operator-supplied formatted public archive
`openwrt-mesh-builder.tar(4).gz`, compared with the reviewed v2 archive.
No file additions, removals or mode changes; 23 Python files and this
coverage document changed. Static AST comparison of all 94 Python files
found only formatting, four import reorderings and one shifted type-ignore
line. The four import reorderings were inspected; no algorithm changes
were identified. All five JSON files parse. The current snapshot hashes
and fingerprint are refreshed; historical owner evidence is preserved.
The operator reports running format.py; its final output and exit status
were not supplied. Full generation after formatting and live target tests
remain unverified. Semantic review status remains PARTIAL.

## Generated output versioning

Operator requires generated node trees in private Git. Removed the generated/
ignore rule and updated the source boundary documentation. The shared sync
scripts already copy .gitignore and do not copy generated node trees to the
public repository. Git ignore behavior checked in an isolated test repository.
No runtime code, templates or generation behavior changed. Snapshot hashes
and fingerprint refreshed; historical owner evidence remains unchanged.
The direct-list differences, firstboot review and live deployment remain open.

## Historical unified server material paths (superseded)

The earlier v2 candidate used interfaces/ for direct, reverse and ring
links. Both the generator and explicit v1 migrator call server_key_path;
server runtime aliases and key contents are unchanged. Router and EXIT hub
names must be distinct ignoring case. The generation entrypoint rejects
unexpected material paths under configured servers before generated cleanup.
An external one-time micro-migrator moves earlier v2 files without rewriting
key contents; it is not part of the ordinary generator or public repository.

Executed on the example topology: synthetic v1 AWG configs for 48 server
keys, old/new migration helper comparison and generation path selection
with a stubbed key_pair. The micro-migrated tree matches the new migration
helper output byte-for-byte; repeat run moves zero keys. The tests use
synthetic markers, not real decrypted keys. Config and filename collisions,
symlinked key rejection and generation layout rejection were exercised.
Example coverage: 120/120 schema, 50/50 scenarios. Python AST: 94 files;
JSON parse: 5 files. Full formatter, real private migration, full generation
and target execution have not been run on this candidate. Snapshot hashes
refreshed; historical owner evidence retained, overall review PARTIAL.

## Operator-facing CLI and generation report corrections

Baseline: v2-interfaces public archive; its 129 source hashes and fingerprint
were independently verified before editing. The scoped changes are JSON-safe
marker transformations, explicit plaintext editing for key lookup, CLI and
README usage, whole-generated-tree change reporting and root cache ignores.
Normal config loading remains strict; external key paths and schema checks
remain required. Existing marker names, encryption algorithm and material
paths are unchanged. Firstboot commit behavior, runtime templates, OpenVPN
certificate issuance/revocation and migration scripts are unchanged.

Executed on temporary synthetic data with real ChaCha20-Poly1305 keys:
CLI encrypt/decrypt-marked/re-encrypt/decrypt round trips, quoted/backslash/
multiline/Unicode JSON values, wrapped markers, unchanged files, category
selection, strict loader, text export, unsupported markers, duplicate JSON,
internal/missing key rejection and unrepresentable plaintext markers passed.
Additional JSON staging and assert-no-markers checks passed. Generation
entrypoint exercised with generation, network and validation calls stubbed:
removed router/server files and unexpected files are reported, unchanged
files and persistent material preserved, failure reporting and generated
root symlink rejection passed. Six isolated git check-ignore checks passed
for root caches, generated APKs/server output, temporary ImageBuilder trees
and permanent materials. Example coverage: 120/120 schema, 50/50 scenarios.
Python AST 94/94, JSON 5/5; original format.py built-in checks reported zero
violations across 153 files. Full formatter stops at missing black, mdformat,
prettier, ruff, shellcheck, shfmt and yamlfmt. Real private generation,
full formatting, firstboot review, direct-list content comparison and live
deployment remain unverified for this candidate. This is scoped verification,
not full semantic or runtime acceptance. Historical owner evidence retained;
current snapshot refreshed; review status PARTIAL.

## Split material paths by peer type

Baseline: v2-operator-final. The split material path contract in materials.md
supersedes the historical unified server layout. Mesh, direct/reverse EXIT,
EXIT ring and local WG/AWG Access paths changed; filename spelling, key
content, alias algorithms, Access clients and OpenVPN PKI paths did not.
Global name validation retained because runtime interface names still share
namespaces. The explicit v1 migration helper and standalone v2 micro-migrator
write the same destinations; no implicit generation-time migration. Unknown
or ambiguous legacy names and collisions require operator review, not a
replacement key. Generation rejects old layout for configured nodes before
output cleanup.

Executed on the example topology: actual generation path-selection functions
with stubbed key retrieval/public derivation/rendering, synthetic v1 material
extraction helpers and both old v2 directory variants. All 145 WG/AWG key
paths and synthetic marker values matched; the micro-migrator moved 137 keys
from fully unified layout and 89 from the earlier split-server layout;
repeat runs moved zero keys, bytes and key file permissions unchanged.
Destination collision, unknown/ambiguous interface name, symlink and old
layout rejection passed. These checks do not execute the full v1 conversion,
real encryption or actual firmware/server deployment. Private data, full
format.py, complete generation, firstboot review and direct-list comparison
remain unverified on this version. Source snapshot updated; review PARTIAL.

## Unify permanent Access group materials

Baseline: v2-split-materials. The current materials.md contract supersedes
historical Access paths: WG/AWG local server.key and clients/<user>.key;
OpenVPN ca/, server/, clients/<user>/ under the same access/<group>/ root.
Mesh/EXIT paths, config schema, encryption, VPN profile formats, and runtime
interface names are unchanged. The v1 extraction helpers and explicit
standalone v2 micro-migrator select the new locations. The migration checker
uses the new CA path. Old layout is rejected by the normal generation entry
before generated output cleanup. Destination conflicts and ambiguous old
keys require manual review; no automatic migration or credential rotation.

Executed in isolated example repositories with temporary master keys:
old and new generation cores, actual OWMB encryption and OpenSSL PKI,
X25519 key operations in place of the unavailable wg CLI, identical test
IP-list input, and fixture server authorized_keys (ssh-keygen unavailable).
No package downloads or live nodes. Built-in validation passed on both
versions. All 159 permanent material files matched in bytes and file modes
under their mapped paths; all 463 generated files matched in bytes and file
modes. Repeat clean generation matched. Three previous v2 layouts migrated
(15, 99, 147 moves), all preserving the same materials, repeat moves zero.
V1 extraction helpers applied to the synthetic v1 tree matched 159 files;
checker comparison with firstboot comparison omitted gave 467 OK and no DIFF.
Old-layout rejection, a WG user named server, duplicate destination and PKI
collision preflight passed. This does not execute full v1 config conversion
or real private migration. Current source snapshot updated;
prior owner evidence retained, full semantic review and live verification
remain PARTIAL.

## Separate downloaded and persistent APK sources

Baseline: v2-access-materials. Package cache and operator-owned inputs use
separate version/board/arch trees. Metadata package name determines local
precedence; duplicates within one source fail. The private sanitize script
preserves local APKs and deletes cache. Old unclassified root entries fail
before deletion or generation; no implicit package migration. Config schema,
firmware build input paths, and material migration are unchanged.

Executed ten targeted fixture scenarios using the actual Python package
functions with a stub apk adbdump command and download callback: source
paths, old layout refusal, metadata-name precedence and destination cleanup,
download skip/cache reuse, cache deletion and local-only copy, standalone
refresh, duplicate/arch/non-APK rejection, Git ignore boundaries, sanitize
old-layout refusal, and repeat sanitize using sh and BusyBox ash. Local
fixture APK and index bytes preserved. No real APK downloads, APK parsing
by native apk, ImageBuilder build or live deployment were executed. Example
schema 120/120 and scenario 50/50; all Python files parsed. Original format.py
built-in checks across 153 public files and four private scripts: zero
violations, zero Python/shell line-length findings. Full formatter blocked
by missing black, mdformat, prettier, ruff, shellcheck, shfmt and yamlfmt.
Current source snapshot refreshed; historical owner evidence retained.
Scoped package verification only; review remains PARTIAL.

## Explicit v1 package migration follow-up

Baseline: v2-package-sources. The explicit v1 migrator now copies the old
packages tree into packages/cache inside its temporary overlay. It rejects
symlinks, special files and non-directory roots. The original source is
untouched. Operators classify their own APKs manually before cache refresh
or sanitize; no automatic classifier or v2 package micro-migrator.

Executed eight CLI/fixture cases using the original public v1 config and
an isolated synthetic master key: absent and empty packages, nested byte
and mode preservation, rejection of nested symlink, FIFO, non-directory
root and symlink root, and migration followed by local classification and
sanitize. Source file contents unchanged in all cases; rejected migration
left no destination or temporary overlay. No real private PKI or native
APK installation was exercised. Repeated all ten package fixture scenarios
with stub metadata/downloads; schema 120/120, scenarios 50/50, AST 94/94,
JSON 5/5, private sh and ash syntax 4/4. Original format.py built-in checks
and line-length checks passed for the archive trees; full formatter blocked
by seven missing tools as above. Only the affected migration contract and
current source snapshot were updated. Broader review remains PARTIAL.

## Versioned downloaded APK cache

Baseline: v2-final-release. Remove the root package cache ignore rule; both
package branches and generated APK copies are tracked in private Git.
Keep sanitize, package generation, refresh and migration unchanged.
Sanitize deletes cache but preserves local APKs. Restore committed cache
before generation to avoid implicit downloads of missing packages.

Executed a temporary Git repository fixture: both APK branches and generated
APK copies are not ignored; ImageBuilder cache is ignored. Committed fixture
APKs, ran the unchanged sanitize script with sh and BusyBox ash, verified
cache and generated removal, local byte preservation and Git cache restore.
No APK downloads or firmware build. Baseline 129 source hashes and fingerprint
matched; only .gitignore changed among source paths. Current snapshot updated;
historical evidence retained and broader review remains PARTIAL.

## Current snapshot and operator migration review

Baseline: `openwrt-mesh-builder-v2-final-git-packages.tar.gz`, verified against
all 129 hashes and the preceding manifest fingerprint. Current input:
`openwrt-mesh-builder.tar(5).gz`. Both contain the same 153 regular files and
file modes. Seven source files changed: `scripts/generate_configs.py`,
`scripts/migrate_layout.py`, `tools/config_io.py`, `tools/materials.py`,
`tools/packages.py`, `tools/secrets.py`, `tools/secrets_cli.py`. Unified diffs
show only formatting; Python ASTs including type comments are identical.
All other 122 source files and all non-source files match in bytes.
Provisioning and materials are the affected primary owners; no behavior or
contract change was identified. Historical per-owner review baselines are
unchanged. No implementation changes are made by this documentation overlay.

Fresh checks on the current public archive:

- `python3 -B tools/check_config_coverage.py`: exit 0, schema 120/120 and
  representative scenarios 50/50, missing zero. These are example coverage,
  not code-path coverage.
- Python AST parse 94/94; JSON parse 5/5; `busybox ash -n` 14/14 shell scripts.
- Exact inventory/ownership partition 129/129 paths across ten owners;
  all document dependencies resolve. Recomputed SHA-256 and sorted-path
  fingerprint. Static local Markdown link targets and Python symbol anchors
  resolve (95 and 71 references, respectively).
- Operator-supplied `format(2).py` read-only classification and built-in checks:
  153 files, 141 formatting tasks, zero type mismatches, byte-policy violations
  or Python/shell line-length violations. The full formatting/lint pass is
  unavailable here: black, mdformat, prettier, ruff, shellcheck, shfmt and
  yamlfmt are missing. No claim of full formatter completion.

Operator evidence (separate private repository, not a local rerun):

- A v1 Git worktree and current v2 private tree were compared using
  `check_migration_access.py`. The repeated summary reported 1198 OK,
  28 DIFF, 21 REVIEW and three SHARED external key locations. The checker
  returned failure because it reports raw differences, not accepted
  differences. The five custom.sh diffs were reconstructed and checked:
  only leading indentation differs. All 23 remaining DIFF paths are
  ipsets/direct.txt; the operator accepts dynamic list refresh as expected.
  The actual upstream list change was not independently reconstructed.
- Reviewed the supplied 4016-line firstboot diff for all 21 routers.
  Individual commands match after moving the three DNS settings before
  Wi-Fi, removing function/script wrappers and accounting for indentation,
  extra commits and the separately generated OpenVPN hotplug. All 86
  encrypted secret payloads match including line breaks; the three PPPoE
  blocks and five custom command sequences retain their content. The
  supplied common-part hash counts show one identical shared body per
  version across all 21 routers. Visible shared diff changes are identical
  across routers and retain the same normal-path command behavior.
- Operator directly compared the old OpenVPN hotplug heredoc with the
  generated file: only `# shellcheck disable=SC2154` was added. The new
  file's executable permission was not independently confirmed. Firstboot
  separation changes commit boundaries and error/return semantics (notably
  custom firewall creation failures); no assertion of failure-path or live
  execution equivalence. The checker compares generated file bytes, including
  generated APK copies, but not the complete package source/cache trees.
- The three SHARED results establish common external key paths, not their
  historical bytes. No private keys, ciphertext, router names or private
  configuration values are included in this public evidence record.

These results supersede the earlier pending static firstboot and raw-DIFF
reviews for the supplied operator comparison. No unexplained content change
was identified in that comparison; executable permission of the relocated
hotplug, independent historical key/cache verification and live acceptance
remain open. OpenVPN certificate
revocation was a documented implementation limitation at that baseline, not a
passed security check. Snapshot synchronization was COMPLETE; broader semantic
review and product/runtime acceptance remain PARTIAL. No automatic refactor.

## OpenVPN CN authorization and server identity

Baseline: `openwrt-mesh-builder-v2-final-synced.tar.gz`. The two approved
changes are described in [access](components/access.md). Six Python paths
changed: config_builder, layout, openvpn_model, generate_clients,
generated_files and validate_access. PKI, material storage, WG/AWG,
network, firewall, runtime templates and server deployment code are unchanged.
No config schema or persistent material format change, no migration, no CRL.
The current snapshot records these six implementation changes; historical
owner evidence baselines are retained and not promoted to full reviews.

Executed checks (isolated public example, no private data):

- Full offline baseline and candidate generation with artifact validation:
  9 routers, 5 EXITs. All 159 permanent material files have identical bytes
  and modes. Of 472 original generated files, only 5 OpenVPN profiles/configs
  changed; 3 empty CCD files were added. All 467 other generated files have
  identical bytes and modes. OpenSSL actually generated and validated PKI;
  X25519 substitutes for unavailable wg, synthetic SSH authorized_keys and
  direct-list entries substitute for SSH key generation and downloads. No
  APK/ImageBuilder or remote execution. The initial subprocess-based wg
  substitute timed out; the in-process substitute completed the checks.
- Clean regeneration after removing one user and emptying another group:
  removed profile and CCD entry absent, empty CCD/client directories exist,
  remaining profiles and all 159 materials identical; artifact validation
  passed. The host nobody user can read the remaining CCD entry and traverse
  the empty directory. ImageBuilder/target permission propagation not tested.
- 20 negative checks rejected: 8 invalid/reserved CNs, duplicate CN, stale
  CN and DEFAULT entries, missing CCD entry, incorrect file/directory modes,
  nonempty file, symlink, missing empty CCD directory, and each missing
  security directive. Restored valid artifacts accepted.
- Schema/scenario checker: 120/120 and 50/50. Python AST 94/94, JSON 5/5,
  BusyBox ash syntax 14/14; Python/shell line limit checked. Operator formatter
  full run blocked by missing black, mdformat, prettier, ruff, shellcheck,
  shfmt and yamlfmt; built-in checks run separately under the repository name
  with its original README exclusion. No claim of full formatting/lint pass.

Scope is PARTIAL for target acceptance: actual OpenVPN handshakes, removal
and wrong-server-CN rejection on OpenWrt, and real firmware builds are not
executed. Reusing an old authorized CN reauthorizes its old certificate;
use a new identity and CN for a compromised key. Old client profiles require
one-time update. Empty generated directories must be recreated by generation
before building after Git checkout. Other outstanding baseline risks remain.

## Server activation: optional iperf3 and mandatory owned timers

Baseline: `openwrt-mesh-builder-v2-openvpn-final-repocontext.tar.gz`, identical
in bytes to the operator's `openwrt-mesh-builder.tar(6).gz`. Contract and
acceptance criteria are in [deployment](components/server-deployment.md).
Only `templates/server/root/deploy.sh` and `tools/server_deploy_guard.py`
change among 129 material source paths. Existing unit definitions, manifest
ownership, firewall, packages, router generation, OpenVPN and history protocol
are unchanged. The stock iperf3 service is optional and is never stopped or
removed by OWMB. The newly enabled listener can be exposed on WAN if the
host firewall permits it; no WAN allowance or bind-setting change is made.
Both managed timers are now checked after activation. Inactive timers fail
apply, not forwarding; deployment version output is still written during
activation before final service checks, as in the baseline.

Executed checks (isolated temporary fixture; no real service or network changes):

- BusyBox ash with mocked ss/systemctl: 8/8 cases passed (occupied listener,
  free port/start, active service without listener, start failure, missing
  listener after successful start, first/second probe failure, listener
  appears during active-service check). No restart or enable of an existing
  listener/active service. Failure paths are warnings with status 0.
- Python mock of `server_deploy_guard.apply`: 7/7 cases passed (all active,
  each of the five mandatory services/timers inactive individually, all
  configured AWG instances inactive). The initial fixture lacked an ipset
  field; corrected the mock of ipset_names and reran all cases. These checks
  execute the actual activation verification logic, not real systemd.
- `python -B tools/check_config_coverage.py`: 120/120 schema and 50/50
  scenarios, no missing items. Python AST 94/94, BusyBox ash syntax 14/14,
  JSON parse 5/5, shell/Python line limit passed. Operator formatter built-in
  file checks and classification passed for all 153 files (141 formatting
  tasks); full formatter run exited 1 before formatting because black,
  mdformat, prettier, ruff, shellcheck, shfmt and yamlfmt are unavailable.
- Snapshot SHA-256 and exact primary owner partition 129/129; historical
  owner evidence baselines retained. Local knowledge-pack links checked.
  Same-session static navigation from INDEX to deployment, operations and
  monitoring; no independent cold-start run. No new private material included.

Scoped SYNC records the current contracts, source hashes and evidence.
Product acceptance remains PARTIAL: real Ubuntu activation/reboot, service
bind settings, peer iperf measurements, timer execution and shared-host
behavior have not been tested here. Previous OpenVPN acceptance gaps remain.

## Monitoring: compressed streaming and idle timeout

Baseline: `openwrt-mesh-builder-v2-server-services-fix.tar.gz`. Only
`scripts/collect_traffic.py` and `tools/traffic.py` change among the 129 material
source paths. The current snapshot is not a full owner re-review. The collector
reads the existing published gzip files directly over SSH; the server producer,
manual history command, schema, cursor and Grafana are unchanged. No server
redeploy is necessary. A failed transfer restarts the batch on the next alias;
partial downloads are not resumed. Retention and clock limitations remain.

Executed isolated checks using the actual collector and parser, a local shell
fixture for remote history and a fake SSH executable (no actual remote hosts):

- File selection by cursor, exact compressed-byte header and empty history.
- Slow transfer continuing beyond the idle timeout while bytes arrive; stall,
  short/oversized response, invalid header, nonzero exit, SSH failure and
  cancellation. Initial subsecond idle-timeout fixture was too sensitive to
  process scheduling; rerun with longer test limits passed.
- Concurrent two-EXIT import, alias fallback and repeated empty collection with
  no duplicates; corrupt gzip rejected. Truncated gzip, incomplete frame and
  out-of-range SQLite integer roll back earlier frames in the same transaction.
- Schema/scenario checker: 120/120 and 50/50. Python AST 94/94, JSON 5/5,
  BusyBox ash syntax of .sh files 9/9, Python/shell line limit checked.
  Built-in formatter file checks and classification passed (153 files, 141
  tasks). Full operator formatter blocked by missing black, mdformat,
  prettier, ruff, shellcheck, shfmt and yamlfmt. Source hashes and exact
  primary owner partition verified 129/129.

Target acceptance PARTIAL: actual SSH to production EXITs, slow real network,
terminal rendering under interactive load and real Grafana refresh not tested.

## Unexpected material path rejection

Baseline: `6a298ee` (operator deployment commit). Full-tree material path
closure added in `tools/materials.py` and wired into
`scripts/generate_configs.py`; contracts updated in materials, provisioning,
access and README. Validation runs before package resolution and generated
output cleanup. Missing expected paths remain generatable; unexpected files,
directories, symlinks and special files fail; the recognized OpenVPN CA
serial file is allowed. No pruning or migration was added.

Executed on this candidate:

- Direct `validate_material_layout(cfg)` with the current config: passes on
  the existing materials tree (326 files, with optional `ca.srl` absent).
- Added `materials/routers/semen/routers/JunkIn.key`; ran
  `./scripts/generate_configs.py`: exit 1 with
  `ERROR: unexpected material path: materials/routers/semen/routers/JunkIn.key; remove or migrate before generation`. `generated/` status was unchanged and
  the junk file remained.
- Removed the junk file; direct validation passes again.
- Positive run of `./scripts/generate_configs.py`: generation finished
  successfully and produced exactly the committed generated tree. The SSH
  helper needed an escalated shell because `~/.ssh/mesh` is read-only in the
  workspace sandbox; `python3 -B -m tools.ensure_ssh_keys` and
  `python3 -B -m tools.validate` then passed.
- Python AST parse and \<=100-column check for both changed Python files;
  `git diff --check`.

Not executed: router image builds and live deployment. Full semantic review
of unrelated owners and historical target behavior remains outside this scope.

## Host state outside the repository and optional user services

Baseline: `8352b33` with a clean tree. Operator request: the collector database
and Grafana state must not be created inside `router-autoinstall`, because
`format.py` walks all of `/home/karen/git` without consulting `.gitignore` and
`git-update.sh` lists ignored files; an always-on background collector was
requested as well. Approved choices: state in `~/.local/share/owmb` and two
systemd user units. Changed source paths: `.gitignore`, `grafana/compose.yaml`,
`grafana/start.sh`, `scripts/collect_traffic.py`, `tools/default.py`; new
`scripts/install_monitoring_services.py`. Contracts updated in monitoring,
CONTEXT and operations; README updated. No server, template, schema, generated
artifact or config.json change. `traffic/` and `.grafana-data/` are no longer
ignored because nothing creates them in the repository.

Executed checks (isolated fixtures with fake `ssh`, `docker`, `systemctl` and
`loginctl`; no real EXIT, Docker daemon or systemd manager):

- Defaults: `TRAFFIC_DB_PATH` is `~/.local/share/owmb/traffic/traffic.sqlite`;
  `OWMB_STATE_DIR` overrides it, an empty value falls back to the default and
  `~` expands.
- Collector with a fake SSH returning one gzip frame for both configured EXITs:
  the first run imported one snapshot per EXIT into
  `$OWMB_STATE_DIR/traffic/traffic.sqlite` (mode 600), the second run imported
  none and kept 4 counters and 2 metrics; no `traffic/` or `.grafana-data/`
  appeared in the repository; explicit `--db` still selects another file.
- SIGINT during a stalled transfer in `--watch`: exit 130 after 3 s, no
  leftover `owmb-traffic-*` directory, `PRAGMA integrity_check` ok.
- `grafana/start.sh` with a fake `docker`: creates `traffic/` and
  `grafana-data/` (mode 700) and the database under `OWMB_STATE_DIR` and calls
  `compose -f grafana/compose.yaml up -d` with `OWMB_UID`, `OWMB_GID` and
  `OWMB_STATE_DIR` exported; `stop`, `status` and `logs` pass the same
  environment; a relative `OWMB_STATE_DIR` exits 1 without creating anything.
  Real `docker compose config` renders both bind mounts from `OWMB_STATE_DIR`.
- Installer: writes both units, then daemon-reload and enable --now for the
  collector and Grafana in that order; a rerun leaves identical files
  untouched; a differing file is refused before daemon-reload and replaced
  with `--force`; an unavailable user manager exits 1 before any write; a
  failed Grafana enable leaves the collector enabled; disabled linger prints a
  warning; a repository path with trailing whitespace is rejected.
  `systemd-analyze verify --user` accepts both generated units.
- DEFECT found and fixed during verification: a quoted `WorkingDirectory=` is
  rejected by `systemd-analyze verify` ("path is not absolute"), so the
  installer writes that value unquoted with `%` doubled and rejects paths with
  leading or trailing whitespace or non-printable characters. `ExecStart=`
  paths stay quoted.
- `python3 format.py --keep-empty-dirs` from `/home/karen/git`: OK, 2447 files,
  1012 formatting tasks, 0 failed tasks, 0 type mismatches, 0 violations; only
  the listed router-autoinstall paths differ from the baseline afterwards.
- `python3 -B -m tools.validate`: OK. `python3 -B tools/check_config_coverage.py`
  exits 1 with output identical to a baseline worktree of `8352b33`; the
  operator `config.json` causes it, not this change.

Not executed: starting either unit under a real systemd user manager (the
isolated workspace cannot create control groups), real SSH collection from
production EXITs, real `docker compose up` and Grafana UI, boot-time start
with linger. Unit restart, start limit and stop semantics rest on
`systemd.service(5)` and `systemd.unit(5)` of systemd 262, not on a run.

## Anonymous Grafana access

Baseline: the working tree with host state outside the repository and optional
user services (previous section). Operator request: no password for Grafana on
the LAN. Changed source paths: `grafana/compose.yaml` (anonymous enabled,
`GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer`) and `grafana/start.sh` (start message);
monitoring contract and README updated. No other behavior change; the admin
account and its password remain for administration.

Executed checks (local image grafana/grafana:13.3.0, throwaway container on
127.0.0.1:3300 with a temporary named volume, removed afterwards; the
operator's own container was not touched):

- `docker compose config` renders `GF_AUTH_ANONYMOUS_ENABLED: "true"` and
  `GF_AUTH_ANONYMOUS_ORG_ROLE: Viewer`.
- Anonymous requests: `GET /` returns 200 without redirect,
  `GET /api/dashboards/home` returns 200 and points to the provisioned Overview
  dashboard, `POST /api/dashboards/db` and `GET /api/users` return 403.
- The running container before the change returned 302 to `/login` and 401 for
  the home dashboard API.

Not executed: recreating the operator's container with the new compose file
and the provisioned SQLite datasource under anonymous access; the plugin was
not installed in the throwaway container.

## Top speed in Device Traffic

Baseline: `e95aed4` plus the operator's working tree. Operator request: the
bandwidth graphs do not show who used the speed over an interval; a volume
ranking was not needed. `grafana/dashboards/03-device-traffic.json` gains two
per-EXIT tables below the bandwidth graph, Top devices by speed and Top
subnets by speed: top 20 by peak download rate within the selected range and
the EXIT/subnet/IP filters, with the average rate over the intervals that
have traffic, and links to the clicked device or subnet. The packet rate
panel moves below them. No schema, collector or SQL view change; monitoring
contract and README updated.

Executed checks:

- Both panel queries run read-only against the operator database: the 6 h
  range with all filters takes 0.3 s on FR1 and 1.3 s on SE1; for a 15-minute
  interval the leading device reached 32.9 Mb/s on FR1 and 204.9 Mb/s on SE1,
  matching the bandwidth graph; an empty range returns no rows.
- The same two queries with substituted variables, sent to the running
  Grafana datasource plugin through `/api/ds/query` as anonymous Viewer,
  returned status 200 with the same rows and columns.
- DEFECT found and fixed during the first volume-based version: grouping
  `traffic_rates` by subnet directly made SQLite scan counters without the
  IP seek and the 6 h query took 43 s on SE1. Both final queries aggregate
  per-IP rows first.
- Dashboard JSON parses and the file is ASCII.

Not executed: rendering the tables in a browser. The running container held
bind mounts of `grafana/dashboards` and `grafana/provisioning` directories
that were replaced on the host after it started, so provisioning could not
read them. After the container was recreated, provisioning finished without
errors and the API reported the 10 panels.

## Config-derived names in dashboards

Baseline: `75dde39` plus the operator's working tree. Operator request: show
who is behind a subnet and a device in Grafana, mark Access, and show device
names from config.json. `tools/traffic.py` adds `ip_names` and
`subnet_names`; `tools/traffic_names.py#name_rows` derives labels from the
typed model (router LAN subnet -> router name, gateway -> name with (router),
Access subnet -> router: group, Access user -> user,
DHCP host -> name) and `refresh_names` rewrites the tables only when rows
change. `collect_traffic.py` reloads config.json and refreshes names every
cycle. Dashboards LEFT JOIN the tables, keep the raw CIDR/IP columns for data
links, and the subnet/ip variables return `__text`/`__value`.

Executed checks:

- Collector restarted with the new code: `ip_names` 68 rows, `subnet_names`
  31 rows. DEFECT found and fixed: AccessGroup.subnet is a /24 prefix, not a
  CIDR; the first refresh stored keys like 192.168.9, then the rows were fixed
  to 192.168.9.0/24 and the table rewritten.
- The changed panel queries sent to the running Grafana datasource plugin as
  anonymous Viewer returned names: Subnet column shows Elisey, EmilMama, Anna,
  Cher and Cher: Family; Device shows Mac, Ksusha, and the IP
  for unknown addresses. Variables return \_\_text/\_\_value pairs (27 subnets,
  254 ips) with names.
- Provisioned dashboards report the named panels in Overview, EXIT Details and
  Device Traffic.
- `format.py` cannot finish on the workspace because the operator's
  `amneziawg-openwrt-package/.i18n-work` tree (408 files) now fails checks;
  router-autoinstall has no violations.

The Access subnet label was later shortened from `<router>: Access <group>` to `<router>: <group>` and the (access) suffix was dropped from Access user names; the Overview and EXIT Details Top devices tables and Device Traffic Selected devices gained a Subnet name column so LAN and Access stay distinguishable.

## First sample in EXIT sample status

Operator request: show when the stored history begins. The Overview EXIT
sample status query adds `datetime(MIN(ts),'unixepoch')` as First sample UTC
before Last sample UTC; the panel still covers all stored samples for the
selected EXITs. No schema change. Verified through the running datasource
plugin: columns are exit, First sample UTC, Last sample UTC, Age, Samples.

Not executed: rendering in a browser.

## Package identity and generated package validation

Baseline: `1b03397` plus the operator's working tree. Change: cached and
downloaded release APKs are checked against the requested package name and
profile arch (or `noarch`) before cache reuse or replacement; generated router
package directories are checked for unexpected entries, metadata arch,
duplicate names and all `REQUIRED_RELEASE_PACKAGE_NAMES`. Dead local variables
were removed from `topology_svg.py`, `validate_firewall.py` and
`validate_tunnel_files.py` without changing behavior. The `provisioning`
contract and README describe the package checks. Historical per-owner evidence
baselines are retained; this is not a full semantic revalidation.

Executed checks:

- `./tools/check_config_coverage.py`: exit 0, schema 120/120 and representative
  scenarios 50/50, missing zero.
- `black --check --diff tools scripts`: 96 files unchanged; `ruff check --select F tools scripts`: passed; `python3 -m compileall -q -j 1 tools scripts`: passed.
- Fixture checks (not committed): the package identity helper accepted a valid
  package and rejected wrong package name and wrong arch with exit 1; cached
  and fake-download branches accepted a matching package, rejected a wrong
  identity, and removed the failed download staging file. The generated
  package validator accepted a complete package set and rejected a missing
  required package with exit 1.
- Current `tools.validate.main([])` against the operator's private generated
  tree returned `OK: validation finished successfully`, with temporary files
  redirected outside that tree. This is operator-local evidence, not a clean
  fixture or target execution.
- `git diff --check`: clean.

Not executed: network downloads, full generation of a fresh tree, firmware
build or router deployment. Broader semantic review remains PARTIAL.

## Access reserved names and generated key markers

Baseline: `e4988fc` plus the operator's working tree. Change: Access group
names are rejected when they collide with reserved stock OpenWrt network
section/device names (`loopback`, `globals`, `lan`, `wan`, `wan6`, `lo`);
generated WG/AWG private-key fields must carry `OWMB_ENC_MATERIAL_V1` markers
before validation derives public keys. Contracts updated in `access.md`,
`materials.md`, `provisioning.md` and README. Historical owner evidence
baselines are retained; this is not a full semantic revalidation.

Executed checks:

- `./tools/check_config_coverage.py`: exit 0, schema 120/120 and representative
  scenarios 50/50, missing zero.
- Model-only negative fixture: the repository example is accepted; changing
  the first Access group name to each of `loopback`, `globals`, `lan`, `wan`,
  `wan6`, `lo` was rejected during model construction with the reserved-name
  diagnostic, before any generation step.
- Key-validator fixtures: `validate_keys.public_key_or_die` and
  `validate_awg_helpers.public_key_or_die` rejected a plaintext value; with a
  temporary `OWMB_ENC_MATERIAL_V1` marker and master key in a temporary
  directory both accepted a valid WireGuard private key and derived its public
  key. The temporary directory was outside the repository and removed.
- `black --check --diff tools scripts`: 96 files unchanged; `ruff check --select F tools scripts`: passed; `python3 -m compileall -q -j 1 tools scripts`: passed with bytecode redirected to a temporary prefix.
- `python3 format.py --keep-empty-dirs` from `/home/karen/git`: 2531 files
  checked, 1021 formatting tasks, 0 failed tasks, 0 type mismatches; exit 1
  only from 69 `underscore in filename` violations in `med/` outside this
  project. The run reformatted `validate_awg_helpers.py` imports and changed
  Markdown.
- MANIFEST file hashes for the four changed source files and the whole-tree
  fingerprint were refreshed.
- `git diff --check`: clean.

Not executed: full generation, generated-tree validation (`tools.validate`),
firmware builds or target/runtime tests. Broader semantic review remains
PARTIAL.

## OpenWrt 25.12.7 example bump, generation and image build

Baseline: `e4988fc` plus the working tree. Change: the public example
`config.json` root `openwrt_version` moved from `25.12.6` to `25.12.7`; README
example commands and the image-name comment were updated. Spine02 retains its
`25.12-SNAPSHOT` override. Because snapshot packages are not built, generation
and image-build verification temporarily set Spine02 to `25.12.7`; the final
example retains the snapshot value and generated artifacts were removed
afterwards.

Executed checks:

- `./tools/check_config_coverage.py` on the final example: exit 0, schema
  120/120 and scenarios 50/50. The intermediate all-25.12.7 example reported
  49/50 because no snapshot version was represented.
- Release `v25.12.7` assets exist for all three custom package repositories;
  ImageBuilder archives for `mediatek/filogic` and `ramips/mt7621` at 25.12.7
  were available.
- `./scripts/generate_configs.py` with the temporary Spine02 25.12.7 override:
  exit 0; generated 9 routers and 5 servers, including v25.12.7 packages and
  example material/SSH keys.
- `python3 -B -m tools.validate`: exit 0 before and after image build.
- `./scripts/build_router_images.py`: exit 0 for all 9 routers; 12 image files
  were produced in `images/` (9 sysupgrade, 3 factory) before cleanup.
- `black`, `ruff`, `compileall`, `format.py` and `git diff --check` were run.
  `format.py` reported no failed formatting tasks; its only violations were
  pre-existing non-project filename rules.

Not executed: 25.12-SNAPSHOT generation/build (snapshot packages are not
built), firmware flashing or boot, live network tests and VPS deployment.
Broader semantic review remains PARTIAL; historical owner evidence baselines
are retained.

## Full static semantic revalidation of all owners (2026-12-24)

Baseline: HEAD 1255bd8e9db52804861f9beecb5e96c3df4b60aa, clean working tree.
Scope: all ten owner documents and all 131 owned source paths, read completely;
the three Grafana dashboards and the two topology HTML templates were inspected
structurally. Repository code was not executed for inspection; only the
project's own read-only validators and linters were run, plus the platform
check below, which called this repository's own firewall builders to generate
`firewall_part` for one router. No source file was changed by this review.

### Executed checks

| Check | Command | Result |
| --- | --- | --- |
| Source freshness | SHA-256 over `MANIFEST.file_hashes`, fingerprint recomputed | 131/131 match; fingerprint matches |
| Ownership partition | `documents[].source_paths` against `file_hashes` | 131 owned, no duplicates, no unowned hashed path |
| Python syntax | `ast.parse` over 96 files | 96/96 |
| JSON syntax | `json.loads` over 5 files | 5/5 |
| Shell syntax | `sh -n` over 14 shell files (shebang or init.d/uci-defaults) | 14/14 |
| Shell lint | `shellcheck --severity=warning` over the same 14 files | 0 findings |
| Line length | Python and shell lines \<= 100 | 0 violations |
| Formatter | `black --check tools scripts` | clean |
| Project lint gate | `ruff check --select F tools scripts` | clean |
| Full lint ruleset | `ruff check tools scripts` | 52 findings; not the project gate |
| Shell formatter | `shfmt -l .` | 14 files need formatting; not changed |
| Config coverage | `python3 -B tools/check_config_coverage.py` | exit 0; schema 120/120, scenarios 50/50 |
| Artifact validation | `python3 -B -m tools.validate` | exit 1: `generated/` absent in the public tree, not executable here |
| Pack links | local Markdown links in `docs/repocontext` | 74/74 resolve |
| Pack anchors | `file#symbol` references | 84/84 resolve |
| Non-public references | code-span paths absent from the tree | 6: private, generated or host tooling |

### Per-owner outcome

| Owner | Owned paths | Claims verified | Corrections applied |
| --- | --- | --- | --- |
| topology | 12 | 55, none contradicted | validator scope is model-derived; OpenVPN file port is not compared |
| exit | 6 | all owned-scope claims, 0 stale anchors | `validate_uci.py` role; per-device precedence mechanism |
| access | 10 | 104 of 107 | validator attribution; wrapper-rebuild caveat |
| firewall | 7 | 67 | zone-creation attribution; per-device wording; guard timer and service; fw4 behavior |
| dns | 4 | 97 | probe-domain requirement; server-list replacement; ownership scope |
| provisioning | 32 | both halves reviewed, 0 stale anchors | relative-import exception; `read_apk_metadata` attribution; `yes`/`y`; skip-direct-downloads rejection (removed in follow-up) |
| server-deployment | 8 | about 260 | `--ssh-connect-timeout` scope; Babel PID check |
| materials | 9 | about 120 | diagnostics location; micro-migrator is external |
| monitoring | 14 | 304 | fixed /24 literal; aggregation across selected EXITs; `ready`-only sampling gate |
| operations | 29 | 82 + 56 | collector referent; recognized-failure set; role-path difference; SVG/canvas/3D edges |

### Platform evidence for the ACL boundary

fw4 (OpenWrt SNAPSHOT r39606-409bd3fdb2) was run in a container on the
`firewall_part` generated by this repository's own builders for Spine01 (76
sections; zone interface binding switched from `list network` to `list device`
because the container has no ubus/netifd; policies, forwarding matrix and rules
unchanged). Observed ruleset: zone MARK rules run in `mangle_prerouting`, zone
rules and forwarding jumps run in `forward_<zone>`, and the base `forward`
chain ends in `handle_reject`. A zone chain reached by `jump` returns to the
base chain when no rule matches (nft(8): implicit return verdict), so a pair
without a `config forwarding` entry is rejected. Consequences for the
contracts:

- `TransitAccess` to LAN is denied by the absent forwarding entry, which
  matches access.md:7-8 and README.md:337.
- `Mesh` and `Exit` to LAN are denied except for the `allow_to_lan` source
  subnets, which matches firewall.md:5 and topology.md:127-128; the ACL rules
  are restrictive, not additive.
- A per-device MARK appended after the global MARK overwrites the global policy
  mark in `mangle_prerouting` before the forward-chain drops that require the
  global mark; verified with a synthetic zone pair, which matches exit.md:18-19.

Not established by this repository's evidence: the project's target OpenWrt
release, device-level behavior and packet tests. Required target evidence remains `nft list chain inet fw4 forward_TransitAccess`, `forward_Mesh`, `forward_Exit` plus packet tests from a
transit client and a mesh peer to a LAN address in a normal EXIT mode and in
DIRECT mode.

### Reviewed gaps, now expanded

The gaps found during this review were written into the owning documents in the
same pass, each verified against source first: topology (alias kinds and
suffixes, the definition of "public", mesh key pairs and blocks,
`validate_exit_rule_network_objects`, `expected_tunnel_ifaces`, stable seeds
and the unique-address scope); exit (table, interval and exit-section
requirements, generator and model details, runtime route and status
interface); firewall (generated rule inventory, `awg-server.sh` and
`update-ipsets.sh` prerequisites, zone-creation attribution, guard units);
server-deployment (key append gating, name binding, kernel predicate,
`deploy.sh` activation and version handling, `awg-server-network.service`,
staged `authorized_keys`); materials (closure details, marker cache,
diagnostics, validator limits, CLI and signing directories); monitoring (unit
lifecycle, producer preconditions, collector limits, Grafana provisioning,
installer rules, label overwrite order); access (server interface, keepalive,
OpenVPN options, temporary key directories, validator attribution); dns
(registry parser edge cases, endpoint composition, recovery dependencies,
probe-domain and server-list semantics); operations (CLI flags, timeout
budget, collector and speed-row contract, watchdog behavior, process and
remote-exec details, renderer output and coercions); provisioning (model
invariants, generation and layout details, migration and validator specifics,
build and upgrade CLI).

### Source-side findings still open

- `materials/` and `generated/` are not covered by `.gitignore` in this
  repository, so publishing private key material depends on operator
  discipline; generated trees are deliberately tracked in the operator's
  private Git.
- `format.py` is outside this repository and walks `/home/karen/git` without
  consulting `.gitignore`.

### Status

Static semantic review is COMPLETE for all ten owners on this snapshot, and
`MANIFEST.review_status` is `reviewed` for every document; that status means
static revalidation only. Product, runtime, target, generated and private
acceptance remain PARTIAL exactly as recorded in the sections above. Per-owner
evidence baselines record the current owned source hashes.

## Dead-code cleanup follow-up (2026-12-24)

Operator requested removal of leftover code after the static review. Scope is
source cleanup with no intended behavior change:

- Removed the unreachable Access force path: `access_force`, `FORCED_CA_ONCE`,
  and the `force` parameters through Access generation and OpenVPN material
  functions. Access material remains persistent; `--force` still rotates only
  mesh/EXIT infrastructure keys.
- Removed `--skip-direct-downloads` from `generate_configs.py` and
  `tools/generate.py`; argparse now rejects it as an unknown argument. The
  dead `skip_dynamic_downloads` branch in `build_direct_ipset_lines` is gone.
  The historical rejection correction recorded above is superseded. README,
  provisioning, firewall and CONTEXT were updated.
- Removed the unused third `build_mesh_state` result, unused `extra_blocks`,
  unused parameters (`stage_server_files` name,
  `build_router_runtime_configs` router_name, `router_openvpn_ca_dir` cfg,
  `add_overview_ring_links` width, `ensure_openvpn_client_material` cfg),
  `demo_key`, `parse_csv_names` allow_all, unused `decrypt_file`,
  `transform_file` and u16-range-validator return values (the validator is now
  `_validate_u16_range`), `validate_server_tunnel_key_pair` return value,
  unused certificate `days` overrides and unused monitoring locals.

Affected owner contracts were checked against source. Topology, exit,
server-deployment, monitoring and operations required no claim change; access,
firewall, provisioning, materials, dns and CONTEXT were updated for the removed
behavior. MANIFEST source hashes and fingerprint were refreshed; unaffected
owner baselines are retained.

Executed on the candidate: `ruff check --select F401,F811,F821,F841,F601,F632,ARG` clean; every Python file AST-parses;
changed entrypoint `--help` invocations succeed; both CLIs exit 2 for
`--skip-direct-downloads` as an unknown argument;
`python3 -B tools/check_config_coverage.py` exits 0 with scenarios 50/50.
Not executed: full generation, target tests, deployment or packet tests; no
Access material or certificate was generated. This is static scope only.

## Further dead-code cleanup pass (2026-12-24)

A second pass after the committed cleanup removed more unused code:

- The unused `run` helper in `scripts/generate_configs.py` and its
  `run_checked`/`run_no_capture` imports; the unused `out` helper in
  `scripts/build_router_images.py` and its `run_checked` import.
- The `masq` and `mtu_fix` parameters and dead branches of
  `validate_firewall.py#require_firewall_zone_policy`. Every caller requires
  `mtu_fix=1` and rejects `masq`; behavior is unchanged.
- The remaining "unless skip" wording in provisioning.md; the DNS contractual
  skip wording was removed in the preceding pass.

Remaining candidates after the next pass are listed below.

Executed on this candidate: `ruff check --select F401,F811,F821,F841,F601,F632,ARG` clean; every Python file AST-parses;
`python3 -B tools/check_config_coverage.py` exits 0 with scenarios 50/50.
Logical link and Python symbol-anchor checks pass. Full generation, target
and runtime tests remain unexecuted.

## Remaining dead-code cleanup pass (2026-12-24)

Further static inspection removed the remaining unreferenced code found:

- Duplicate `_router_or_die` in `link_model.py` (the used copy remains in
  `link_alias_model.py`) and `load_routers` in `router_order.py`
  (`config_builder.py` uses `config_loaders.load_routers`).
- Dead `masq`/`mtu_fix` parameters and branches in `generate_firewall.py#build_zone`;
  all generated zones require `mtu_fix=1` and reject `masq`, matching the
  validator.
- Dead `allow_empty` parameter/branch in `package_model.py` package-list
  normalization and its schema/loader call sites (all callers passed True).
- Dead `show_progress=False` branch in `downloads.py#download_file`.
- The SVG renderer's dead direction/speed path: `render_topology_overview_svg`
  mode and from/to branches, `add_speed_legend`, speed-color helpers and
  colormap, `overview_pair_style`, `overview_directed_metric`, arrow markers
  and unused CSS, `PairMetric` speed helpers, top-only wrap-side support,
  and `x_extra`/`y_extra` offsets. The SVG is documented and emitted as
  topology-colored only; rendering geometry is unchanged. HTML/3D output stays
  byte-identical; SVG output loses only unused definitions, speed helpers and
  CSS.
- The unused `.panel-row .spacer` CSS rule in both topology templates and the
  unused `wrap` parameter of `encrypt_material_value` / `width` parameter of
  `wrap_secret_marker_for_shell`.

Executed on this candidate: `ruff` clean; AST parse; renderer comparison of
HEAD output against the candidate for config topology-only, measured and 3D
outputs (HTML/3D differ only by the removed unused CSS rule; SVG removes only
unused definitions, markers, gradient and CSS, with no geometry changes);
`python3 -B tools/check_config_coverage.py` exits 0 (scenarios 50/50); docs
link and Python symbol-anchor checks pass. Full generation, target tests,
deployment and packet tests were not run.

Still open: the `active_ips` SQL view has no consumer in dashboards or
generation code; generic helpers retain optional defaults current callers
never override (`check_files` root, `git_short` cwd, download/SSH timeout
defaults, and layout/CLI helper arguments); MANIFEST owner evidence `scope`
fields still name `HEAD 1255bd8`. These were not changed.

## Direct-list nft include follow-up (2026-12-25)

Operator requested removing the large `direct` list from fw4's per-entry ucode
parsing, then switching the direct list to zero overcoverage with intervals.
Candidate changes:

- `generate_firewall.py` declares the `direct` ipset empty (no `loadfile`) and
  emits a `config include` of type `nftables` at position `ruleset-append` for
  `/etc/ipsets/direct.nft`; `main` remains on `loadfile`.
- `update-ipsets.sh` runs `cidr-squash -q -r -p overcoverage` on the staged
  direct list, so direct.txt carries IPv4 ranges. When `NFT_NAME` is set
  (router UCI `nft_name`, default `direct.nft`), it wraps the same range lines
  in a raw `add element inet fw4 direct { ... }` include; both outputs have
  identical coverage. The server environment leaves `NFT_NAME` unset, so server
  runs do not create the nft file. A change in either file triggers the existing
  reload path. The implementation default for direct overcoverage is 0.
- `generate_runtime.py` and `generate.py` generate, read and write `direct.nft`
  in router trees only. `validate_runtime_files.py` requires it there and
  compares its merged IPv4 intervals with direct.txt.
- Linux EXIT keeps consuming direct.txt through ipset. `ipset hash:net family inet` accepts IPv4 range entries and expands them internally to networks.
- README, firewall.md and provisioning.md were updated.

Target measurements recorded earlier in this session: on `router_emilmama` the
20,202-line CIDR list took 20.7 s in `fw4 print` (20.4 s user); a temporary raw
nft include load of the same list took 4.2 s. These measurements motivated the
change; the candidate itself was not executed on a router.

Executed on this candidate:

- `ruff check --no-cache`, `black --check`, `shellcheck` on update-ipsets.sh and
  `git diff --check`: pass.
- `python3 -B tools/check_config_coverage.py`: exit 0, scenarios 50/50.
- Full `scripts/generate_configs.py` in a scratch copy of the candidate, with
  the example Spine02 version overridden from 25.12-SNAPSHOT to 25.12.7:
  generation and validation succeeded. Router trees contained direct.nft
  (19,412 lines including wrapper) and direct.txt (19,410 ranges); generated
  firewall_part had the include and no direct loadfile. Server trees contained
  direct.txt ranges and no direct.nft. `python3 -B -m tools.validate` then
  exited 0.
- Fake-source update-ipsets run with overcoverage 0: router mode wrote range
  `10.0.0.0-10.0.3.255` to both direct.txt and direct.nft; server mode wrote the
  same range to direct.txt and no direct.nft.
- The fake generator run through `build_direct_ipset_lines` returned the same
  range in both files; `build_firewall_blocks` emitted the include and omitted
  direct loadfile.
- Generated direct.nft loaded into a temporary `inet fw4` set in a network
  namespace and produced the expected interval; validate_direct_nft accepted
  the matching pair and rejected a mutated nft range.
- `shfmt -i 4 -d` still reports pre-existing formatting differences in
  update-ipsets.sh; the changed lines add no new shfmt hunks.
- Read-only check on server_de1 reported ipset v7.19.

Not executed: router image build/deploy, OpenWrt firewall reload with the
generated include, Linux server ipset restore with range input, packet matching,
and 25.12-SNAPSHOT generation. Runtime and target acceptance remain open; do
not deploy from this static and scratch-generation evidence alone.

## Per-user Access routing follow-up (2026-12-25)

Operator approved individual IPv4 egress policies for every Access user,
including OpenVPN with mandatory fixed client addresses, while delivered
client `.ovpn`/`.conf` profiles must not change. Candidate changes:

- `config.json` accepts `routers[].exit_route.access[]`, keyed by Access IPv4,
  with the same six modes and DEFAULT as LAN device policies. The group policy
  remains trusted/transit authorization. Every OpenVPN user requires a unique
  fixed `ip`, and every access-policy IP must belong to such a user.
- The model records access policies by IP and validates required OpenVPN fixed
  addresses plus duplicate source IPv4 across LAN and Access. `generate_runtime`
  writes generated `access_device` sections for every Access user with group,
  user, IPv4, source zone and policy. `generate_firewall` emits initial
  rules with the recorded TrustedAccess/TransitAccess source zone.
- `exit-route.sh` validates and applies `access_device` records through the
  existing per-client mark/rule function, with per-record source zone and
  duplicate IPv4 rejection.
- OpenVPN writes `ifconfig-push` into each CCD file. Client profiles and server `.ovpn` content are
  unchanged. `generated_files.py` checks exact per-CN CCD content.
- The v1-to-v2 migration assigns fixed IPv4 addresses to migrated OpenVPN users;
  their client profiles remain unchanged.
- The sibling LuCI package adds a fixed-row Access routing section using the
  shared policy controls, requires a fixed IPv4 and validates
  duplicate source addresses across Device and Access. Its modal shows the
  group, user and IPv4, and the narrow-screen rules cover both routing tables.
  New strings were added to the translation catalogs.

Executed on this candidate:

- `python3 -B -m py_compile` on all changed Python modules; `black --check` on
  the changed Python set. `ruff check` reports only pre-existing
  TRY004/B009/FURB167 findings in the changed Python files.
- `./tools/check_config_coverage.py`: exit 0, schema coverage 132/132 and
  scenario coverage 54/54.
- Model smoke generation through `build_config_data` and
  `build_exit_route_config` for every router; `build_initial_policy_firewall_blocks`
  and full `build_firewall_blocks` smoke calls; Access rules use
  TrustedAccess/TransitAccess. Negative checks reject an OpenVPN user without a
  fixed IP and policies for an unknown Access IPv4. CCD content matched the
  expected helper output.
- `convert_config` smoke on an OpenVPN-only v1 fragment assigned `.2` and `.3`
  to two migrated users; the full migration/material path was not executed.
- Full generation in an isolated `git archive` copy with temporary copies of
  the external key files and the Spine02 version overridden to 25.12.7
  succeeded. The generated Spine01 tree had four Access policy records, and
  the OpenVPN CCD files contained the configured `ifconfig-push` lines.
  `python3 -B -m tools.validate` then exited 0.
- `shellcheck -s sh` passes; no shell line exceeds 100 characters. Runtime
  functions extracted into a mock UCI harness accepted a valid Access rule and
  rejected a no-IPv4 row and cross-kind
  duplicate IPv4. The mock covers UCI validation, not firewall reload or packet
  matching.
- `node --check` passes; an extracted LuCI validator accepted valid Access
  rows and rejected no-IPv4 policy, bad source zone, duplicate IPv4 and missing
  identity. `msgfmt --check` parses both catalogs; existing header-field
  warnings remain.
- `shfmt -i 4 -d` still reports the pre-existing style differences in
  `exit-route.sh`; the file was not reformatted to avoid unrelated churn.

Not executed: 25.12-SNAPSHOT generation, full v1 migration with OpenVPN
material, image build/deploy, real fw4 reload, packet tests, LuCI browser
interaction, OpenVPN handshake/address assignment, and OpenWrt target tests.
Runtime and target acceptance remain open; do not deploy from this evidence
alone.
