# Secret material and identity lifecycle

## Required boundaries

Ordinary generation preserves valid identity; force is restricted to mesh/EXIT
keys. Never publish decrypted secrets, real private keys, master keys or
sensitive AWG dumps. Access identity survives infrastructure force. Cleanup
must preserve current reusable material and user customizations; see
[provisioning](provisioning.md) and [access](access.md).

## Storage and cryptography (observed)

`secrets.py#encrypt_payload` uses ChaCha20-Poly1305, 32-byte master key,
random 12-byte nonce and marker name as associated data. Marker payload is
unpadded base64url(nonce + ciphertext/tag). `decrypt_payload` authenticates
before UTF-8 decode. OWMB_ENC_SECRET_V1 and OWMB_ENC_MATERIAL_V1 use separate
secrets_key_path and materials_key_path. Relative paths resolve against the
config directory. Missing master-key files generated randomly with 0600.
Plaintext markers are explicit editing formats for secrets_cli, rejected as
normal generation input. Unsupported markers, plaintext persisted private
material and failed authentication are errors, not automatic migration.

`secrets_cli.py`: encrypt and encrypt-material read value from TTY/stdin;
decrypt reads marker from argument/stdin. Tree transforms encrypt-secrets,
encrypt-materials, encrypt-all, decrypt-\* and decrypt-marked-\* explicitly
select categories; assert-no-markers checks plaintext delivery artifacts.
Protect plaintext output and do not pass real secrets as shell arguments.

## Reuse and export

`materials.py#extract_tunnel_private_key_value` reads PrivateKey and wrapped
marker lines through closing brace. `parse_existing_tunnel_conf` returns
(None,None) when absent; otherwise require encrypted material, normalize
plaintext and derive public key. Missing key can generate; malformed or
unauthentic persisted material cannot silently replace identity. In-memory
material_plaintext accepts newly generated plaintext; callers enforce storage
boundary. `remember_encrypted_material` caches single-line marker by plaintext
within process; `stored_key_material` reuses it or encrypts fresh. This avoids
needless diffs, not deterministic encryption or persistent plaintext cache.
`material_file_for_tool` decrypts into caller-owned temporary 0600 file; caller
owns cleanup. `wg_keys.py`, `openvpn_pki.py`, `validate_keys.py` and
`validate_secrets.py` cover key derivation, PKI and correspondence.

`generate.py#main` uses secrets_force for infrastructure, access_force=False.
Client IP assignment is separate from identity; OpenVPN positional CN must be
validated when reordering users. Encrypted UCI, profiles and AWG configs are
not equivalent to deployed firmware, staging and exported decrypted profiles.
Those artifacts need separate protection. Never expose raw material in validator
or diagnosis logs. Prefer AWG latest-handshakes/transfer rather than full show.

## Key loading, cache and PKI edge cases

`secrets.py#ensure_master_key_file` validates existing marker format and
32-byte decoded key; existing file mode is not repaired by the read path.
Missing file creates a random key in a .tmp sibling (0600) then renames it;
parent chmod to 0700 is attempted. `decrypt_payload` calls this same helper,
so decryption with a missing master key can create a new key and then fail
authentication; it does not recover the old data. Back up the real master
keys outside the generated trees; do not rotate merely to clear an error.
There is no lock around creation in this helper. The plaintext-marker cache
is keyed only by plaintext within process, not master-key/config identity;
callers using multiple key contexts must not assume cache isolation.

`generate_mesh.py#build_mesh_material` and `generate_exit.py#build_material_for_exit*`
reuse each endpoint independently: if one is missing, generate that endpoint
only and regenerate opposite public references. Force creates both anew.
In reverse links KeyMaterial server is OpenWrt, client is Linux, unlike direct
EXIT. EXIT ring uses oriented client/server sides; do not infer ownership by
machine type. `network_config.py#get_interface_private_key` requires encrypted
material before derivation. `openvpn_pki.py` uses OpenSSL genpkey ED25519,
req, x509 and verify; issued serial file is in temporary signing directory.
Cert chain/CN and public-key matching are tested by validators, not CRL or
live TLS negotiation. See [access](access.md) for certificate reuse boundaries.

## SSH management

`ensure_ssh_keys.py` and `ssh_keys.py` create/reuse Ed25519 keys outside generated
trees; generated router Dropbear authorized_keys and server staging public keys
correspond to private keys in ssh_key_dir. `router_<slug>` targets LAN .1;
`server_<slug>` targets listen_ip, then exit_ip, then node; `server_<slug>_node`
uses overlay node IP and same server key. `remote_hosts.py` selects aliases.
External key directory survives clean. Server appends only its public keys and
records actual insertions in ledger; see [server-deployment](server-deployment.md).
No broad known-hosts or key replacement as generation/deployment side effect.

## CLI transformation, SSH trust and validator limits (observed)

`secrets.py#iter_files` visits regular files or recursive directory files,
skips symlinks, fails on absent paths. No marker in decoded text means no
rewrite; a detected marker in a non-UTF-8 file aborts. Selected encrypt leaves
already encrypted values unchanged; decrypt-marked replaces encrypted wrappers
with plaintext wrappers; decrypt removes either selected wrapper (plaintext
or authenticated encrypted). Unselected categories are retained. Empty input
cannot be encrypted. --wrap controls output marker layout, not cryptography.
Changed files are written in place with final newline, so a multi-file
transform is neither atomic nor rollback-protected. assert-no-markers scans
for marker names, not arbitrary leaked plaintext. `validate_secrets.py`
recurses values and authenticates markers; it does not assert that every
ordinary string is encrypted. Generation and export have different rules.

`wg_keys.py` invokes wg genkey/pubkey; normalization accepts exact 44-character
base64-style key or a single unique matching token from surrounding text.
Invalid input raises with a truncated preview; `validate_keys.py` also includes
unparsed raw lines in errors. This conflicts with the no-private-material-in-
logs requirement for malformed plaintext input: redact diagnostic output;
no implementation fix is included here. Tunnel CONF validator rejects empty/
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

## Acceptance

Validate encrypted marker categories and key/cert correspondence; run normal
and clean+regenerate preserving identity, force only changing intended
infrastructure material, profile deletion/reorder and staging permissions.
Do not treat example credentials as deployment secrets. Full external-tool,
cryptographic and live key lifecycle checks remain unverified in this review.
