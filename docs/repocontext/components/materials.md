# Secret material and identity lifecycle

## Required boundaries

Ordinary generation preserves valid identity; force is restricted to mesh/EXIT
keys. Never publish decrypted secrets, real private keys, master keys or
sensitive AWG dumps. Access identity survives infrastructure force. Regeneration
must preserve current reusable material and user customizations; see
[provisioning](provisioning.md) and [access](access.md).

## Unexpected material rejection (required)

Before generated-output cleanup, generation validates every existing path
under `materials/` against the paths derived from the current configuration:
routers, servers, links, access groups/users and the recognized OpenVPN CA
serial file. Any unexpected file, directory or symlink fails generation;
`generated/` is not changed. Missing expected material is still generated and
valid existing material is preserved. Rejection does not prune or migrate
anything. Acceptance: adding an unexpected file under `materials/` fails
generation before output changes; removing it allows normal generation.
Expected directories are the materials root, `routers`, `servers`, and per
router `routers`, `servers`, `access` plus per EXIT hub `routers`, `servers`;
empty per-node directories are expected. Symlinks, unexpected directories,
unexpected files and special files all fail. `os.walk` list errors are ignored,
so an unreadable subdirectory is skipped rather than reported.

The operator requires all three configured SSH/master-key locations to be
outside the repository, not merely outside generated/. Relative and expanded
paths and symlink targets must be checked before generation or key writes.
Migration must reject internal locations rather than copy keys into v2.
External key identity and location must be preserved. Acceptance: reject
internal and symlinked-in paths before any generated output changes; accept
external paths, and leave the old and new repositories unchanged on rejection.
Encrypt may create a missing master key; decrypt must fail without creating
a key or its parent directory. Malformed private-key/tunnel-line diagnostics
must not echo the input; parse, non-encrypted-material and master-key
diagnostics retain location and error category, while payload
decode/authentication and key-normalization failures report only the error
category. Acceptance:
missing-key decrypt changes no files; valid encrypt/decrypt round trips;
malformed key values never occur in diagnostic text.

## Explicit editing and export (required)

The secrets CLI must accept the four current marker names in the editing
configuration while normal config loading rejects plaintext markers. External
key path and schema validation still apply. JSON file transformations must
operate on decoded string values and write valid JSON, including quotes,
backslashes, multiline values and wrapped ciphertext. Preserve other JSON
values and skip unchanged files. Text profiles retain their text format.
Acceptance: batch encrypt/decrypt-marked/re-encrypt round trips on config.json;
JSON parse succeeds after decryption; unknown markers and internal key paths
still fail; ordinary config loading still rejects plaintext markers. Explain
all four names, in-place changes and safe export in README and CLI help.

JSON rewrites use `json.dumps(indent=4)` with the default `ensure_ascii`, so
non-ASCII characters are escaped in rewritten files; unchanged content is not
rewritten.

## Storage and cryptography (observed)

`secrets.py#encrypt_payload` uses ChaCha20-Poly1305, 32-byte master key,
random 12-byte nonce and marker name as associated data. Marker payload is
unpadded base64url(nonce + ciphertext/tag). `decrypt_payload` authenticates
before UTF-8 decode. OWMB_ENC_SECRET_V1 and OWMB_ENC_MATERIAL_V1 use separate
secrets_key_path and materials_key_path. Relative paths resolve against the
config directory. Missing master-key files generated randomly with 0600 for encryption or
AWG key derivation, never for decryption.
Plaintext markers are explicit editing formats for secrets_cli, rejected as
normal generation input. Key resolution for CLI editing explicitly permits
OWMB_PLAIN_SECRET_V1 and OWMB_PLAIN_MATERIAL_V1, without relaxing schema or
external key path checks. Unsupported markers, plaintext persisted private
material and failed authentication are errors, not automatic migration.
Generated WG/AWG private-key fields in router UCI and client/server tunnel
configs must keep `OWMB_ENC_MATERIAL_V1`; `validate_keys.py#public_key_or_die`
and `validate_awg_helpers.py#public_key_or_die` reject plaintext before
deriving public keys. OpenVPN inline keys and persistent key files already
enforce the marker.

`secrets_cli.py`: encrypt and encrypt-material read value from TTY/stdin;
decrypt reads marker from argument/stdin. Tree transforms encrypt-secrets,
encrypt-materials, encrypt-all, decrypt-\* and decrypt-marked-\* explicitly
select categories; assert-no-markers checks plaintext delivery artifacts.
Protect plaintext output and do not pass real secrets as shell arguments.

`wg_keys.py#normalize_private_key` strips surrounding whitespace and quotes and
accepts either an exact 44-character key or a single unique key token from the
text; `derive_public_key` passes the key to `wg pubkey` on stdin, never in
argv. `decrypt_payload` rejects a payload no longer than the nonce, and
`b64u_decode` rejects empty or non-base64url payloads.

## Reuse and export

`materials.py` owns readable permanent tunnel private-key paths:

- `materials/routers/<slug>/routers/<iface>.key` for Mesh links, and
  `materials/routers/<slug>/servers/<iface>.key` for EXIT links. Router
  filenames retain the existing UCI interface names (`<peer>In`/`<peer>Out`).
- All Access material is grouped by `materials/routers/<slug>/access/<group>/`,
  independently of protocol. WG/AWG use `server.key` for the local private
  key and `clients/<user>.key` for client private keys.
- `materials/servers/<slug>/routers/<peer>-<in|out>.key` for router links;
  `materials/servers/<slug>/servers/<peer>-<in|out>.key` for EXIT ring links.
  Peer names retain their original case. Existing global router/EXIT name
  validation and runtime AWG aliases are unchanged.
- The explicit v1 migrator writes the split layout directly. Earlier v2
  `interfaces/` directories require the separate one-time micro-migrator
  (external, not part of this repository); generation rejects old layouts for
  configured nodes before output cleanup.
  The micro-migrator classifies by exact configured peer/group names and
  existing interface filename conventions, not by guessing. Unknown or
  ambiguous names and destination collisions fail before moving any keys.
  The same standalone migration moves older flat Access keys and separate
  OpenVPN PKI directories into the group layout. Already split Mesh/EXIT
  keys are retained. Generation rejects obsolete Access paths as well.
  Acceptance: v1 extraction and v2 moves select the same paths as generation;
  existing encrypted values, certificates, and runtime interface names are preserved.
  Run migration with no concurrent writers and retain a backup.
- `materials/routers/<slug>/access/<group>/ca/ca.key` and `ca.pem` for OpenVPN CA;
  `server/` and `clients/<user>/` each contain `private.key` and `cert.pem`.
  The CA serial file, if present, is retained by migration.

`tunnel_private_key` reads encrypted material and normalizes it; missing file
creates a key; force replaces it. Existing malformed/unauthentic material
fails normal generation, not silent replacement. `remember_encrypted_material`
caches single-line marker by plaintext within process; `stored_key_material`
reuses it or encrypts once and remembers the new marker, so persistent
files and generated profiles share the representation even on initial
creation. This avoids needless diffs, not deterministic ciphertext. `material_file_for_tool` decrypts into a caller-owned temporary
0600 file; caller owns cleanup. Persistent key/cert pair files are independent
of generated files. Missing cert/key in a leaf pair generates a new pair;
existing mismatching pairs can fail validation. No automatic pruning of old
material or CRL generation. CN authorization after redeployment is owned by
[access](access.md). No CA private key in generated images.

`generate.py#main` uses secrets_force only for mesh/EXIT infrastructure;
Access material is preserved.
Client IP and OpenVPN CN are explicit in config; see [access](access.md).
Encrypted UCI, profiles and AWG configs are not equivalent to deployed firmware,
staging and exported decrypted profiles. Those artifacts need separate
protection. Never expose raw material in validator or diagnosis logs. Prefer
AWG latest-handshakes/transfer rather than full show.

## Key loading, cache and PKI edge cases

`secrets.py#ensure_master_key_file` validates existing marker format and
32-byte decoded key; existing file mode is not repaired by the read path.
Missing file creates a random key in a .tmp sibling (0600) then renames it;
parent chmod to 0700 is attempted. `decrypt_payload` disables creation and
fails on a missing master key before writing files. Back up the real master
keys outside the generated trees; do not rotate merely to clear an error.
`config_io.py#validate_external_key_paths` now rejects configured paths inside
both the config directory and the source repository, including symlink targets
and the generated root. It runs on loading layout v2, before generation or
master/SSH key creation. SSH relative paths retain cwd semantics; master key
paths retain config-directory semantics. The model-only builder validates
shape, not the filesystem. The check is not an adversarial filesystem sandbox;
individual SSH files or hard links inside an externally configured directory
are not inspected. See [provisioning](provisioning.md) for migration.
There is no lock around creation in this helper. The plaintext-marker cache
is keyed only by plaintext within process, not master-key/config identity;
callers using multiple key contexts must not assume cache isolation.
Only single-line markers are cached: a wrapped persistent marker passed through
`stored_key_material` is re-encrypted as a fresh single-line marker. Persistent
material files are written through `file_ops.write`, which uses a 0600
temporary file plus replace, does not rewrite unchanged content and preserves
the existing mode; an interrupted write can leave a temporary sibling under
`materials/` that the closure then rejects.

`generate_mesh.py#build_mesh_material` and `generate_exit.py#build_material_for_exit*`
reuse each endpoint independently: if one is missing, generate that endpoint
only and regenerate opposite public references. Force creates both anew.
In reverse links KeyMaterial server is OpenWrt, client is Linux, unlike direct
EXIT. EXIT ring uses oriented client/server sides; do not infer ownership by
machine type. `openvpn_pki.py` uses OpenSSL genpkey ED25519,
req, x509 and verify; issued serial file is in temporary signing directory.
Cert chain/CN and public-key matching are tested by validators, not CRL or
live TLS negotiation. See [access](access.md) for certificate reuse boundaries.

`secrets.py#ensure_master_key_file` requires an existing path to be a regular
file whose content matches `MARKER{base64url}` and decodes to exactly
`KEY_SIZE` bytes; the marker is derived from the config key the file is read
for (`OWMB_SECRETS_KEY_V1` for `secrets_key_path`, `OWMB_MATERIALS_KEY_V1` for
`materials_key_path`), and an unknown config key is rejected.
`openvpn_pki.py#issue_ed25519_cert` creates its signing directory under
`LOCAL_TEMP_ROOT`, the process working directory.

## SSH management

`ensure_ssh_keys.py` and `ssh_keys.py` create/reuse Ed25519 keys outside generated
trees; generated router Dropbear authorized_keys and server staging public keys
correspond to private keys in ssh_key_dir. `router_<slug>` targets LAN .1;
`server_<slug>` targets listen_ip, then exit_ip, then node; `server_<slug>_node`
uses overlay node IP and same server key. `remote_hosts.py` selects aliases.
External key directory survives regeneration. Server appends only its public keys and
records actual insertions in ledger; see [server-deployment](server-deployment.md).
No broad known-hosts or key replacement as generation/deployment side effect.

`ensure_ssh_keys.py` writes `HostName` only when the server has `listen_ip`,
`exit_ip` or `node_ip`, and emits the `<alias>_node` block only when `node_ip`
is set.

## CLI transformation, SSH trust and validator limits (observed)

`secrets.py#iter_files` visits regular files or recursive directory files,
skips symlinks, fails on absent paths. No marker in decoded text means no
rewrite; a detected marker in a non-UTF-8 file aborts. Selected encrypt leaves
already encrypted values unchanged; decrypt-marked replaces encrypted wrappers
with plaintext wrappers; decrypt removes either selected wrapper (plaintext
or authenticated encrypted). Unselected categories are retained. Empty input
cannot be encrypted. Simple plaintext marker syntax strips surrounding
whitespace and cannot encode a literal closing brace. Decrypt-marked rejects
unrepresentable brace values or secrets with surrounding whitespace instead
of silently corrupting them. Material wrappers retain the existing whitespace
normalization. For exact arbitrary inputs use stdin encrypt and raw export.
--wrap controls output marker layout, not cryptography. JSON batch transforms
and JSON staging decryption parse unique-key JSON and transform string values,
not serialized text; changed JSON is serialized with four-space indentation.
Changed text files retain the existing final newline behavior. Unchanged files
are not rewritten. Multi-file transforms are neither atomic nor rollback-
protected. assert-no-markers also detects escaped markers in valid JSON;
it scans for marker names, not arbitrary leaked plaintext. `validate_secrets.py`
recurses values and authenticates markers; it does not assert that every
ordinary string is encrypted. Generation and export have different rules.

`wg_keys.py` invokes wg genkey/pubkey; normalization accepts exact 44-character
base64-style key or a single unique matching token from surrounding text.
Invalid input raises without a key preview; `validate_keys.py` reports
parse, empty and non-encrypted input by location without including unparsed
raw lines; key-normalization and payload authentication failures propagate
from materials/secrets without location and append only the library or
normalizer error text, never key data. Tunnel CONF validator rejects empty/
duplicate sections and options and lines outside the key/value grammar;
requires expected section set and derives peer public keys. OpenVPN validator
checks stored CA key/cert correspondence and CN; each inline leaf bundle is
verified against its own embedded CA, with expected CA/leaf CN and key match.
It does not independently require all inline CAs equal the stored CA bytes.

`ensure_ssh_keys.py` validates typed config before creating keys, chmods the
key directory and generated SSH config, generates only missing Ed25519 keys
with empty passphrase, derives authorized_keys from private key using ssh-keygen
-y (not cached .pub). Missing generated node dirs are skipped. Existing private
keys are not rotated or chmod-repaired; invalid keys fail derivation. Generated
authorized_keys is replaced, not merged; live VPS key merge is a separate
operation. Generated SSH config uses root, IdentitiesOnly yes, dedicated
known_hosts, UpdateHostKeys yes and StrictHostKeyChecking no. This is observed
permissive host authentication, not a pinned-host-key security guarantee.
`remote_exec.py` expands env/~ in ssh_key_dir; if generated config absent it
falls back to ordinary SSH config. See [operations](operations.md).

`validate_secrets.py#validate_encrypted_config_secrets` decrypts only strings
that match a marker name and returns for other strings, so plaintext values
pass; it recurses into list items and dict values and does not inspect dict
keys. `validate_keys.py` skips router WG/AWG interfaces whose `private_key` is
empty or absent, and `validate_server_tunnel_key_pair` requires a non-empty
peer `PublicKey` without checking its value. `secrets_cli.py` reads
`config.json` from the working directory and takes non-TTY stdin verbatim, so
a trailing newline becomes part of the secret.

## Acceptance

Validate encrypted marker categories and key/cert correspondence; run normal
and repeat regeneration preserving identity, force only changing intended
infrastructure material, profile deletion/reorder and staging permissions.
Do not treat example credentials as deployment secrets. Full external-tool,
cryptographic and live key lifecycle checks remain unverified in this review.
