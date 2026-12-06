# Secret material and SSH identity

Required: regeneration preserves keys unless explicitly requested; never
publish decrypted credentials in logs, examples, reports or documentation.
`tools/secrets.py`, `secrets_cli.py`, `materials.py`, `wg_keys.py`,
`openvpn_pki.py`, `validate_secrets.py`, `validate_keys.py` own encrypted
config markers, key generation/reuse and validation. Config secrets and
material encryption use separate configured master key paths
(`secrets_key_path`, `materials_key_path`). Only current
`OWMB_ENC_MATERIAL_V1` accepted for persisted private material; old/plain
material is rejected rather than silently converted. Unknown markers fail.
Observed: `secrets.py#encrypt_payload` uses ChaCha20-Poly1305, a 32-byte master
key, random 12-byte nonce and marker name as associated data. Marker payload
is unpadded base64url(nonce + ciphertext/tag). `decrypt_payload` authenticates
before decoding UTF-8. `OWMB_ENC_SECRET_V1` and `OWMB_ENC_MATERIAL_V1` select
different master keys; plaintext markers are explicit editing formats for
secrets CLI only, rejected as generation input. Key file creation uses random
bytes and mode 0600; relative configured paths resolve against config directory.
`materials.py#stored_key_material` reuses cached encrypted representation of
unchanged plaintext to avoid needless diffs. No custom cryptographic algorithm.

Ordinary regeneration preserves existing infrastructure keys; `--force`
rotates mesh/EXIT keys, not Access. Clean preserves material necessary for
reconstruction and current user profiles; see [provisioning](provisioning.md).
Client profiles and runtime staging/firmware may contain decrypted secrets;
protect artifacts and master keys, use real unique values instead of demo
values. Decryption for delivery is not authorization to expose values.

`ensure_ssh_keys.py`, `ssh_keys.py`, `remote_hosts.py` generate/reuse SSH
identity and alias config; keys outside generated trees are not removed by
clean. Remote deployment appends keys and tracks only owned insertions; see
[server-deployment](server-deployment.md). Avoid broad known-hosts or key
changes in the public generation/deployment logic. AWG diagnostic dumps can
expose obfuscation parameters; prefer targeted handshake/transfer status.

Acceptance: validate key pairs and encrypted markers; clean+regenerate
preserves key identity, force only changes intended infrastructure material,
client/server sides remain matched; staging permissions restrict secrets.
Full cryptographic and external-tool execution was not performed in this review.

## Key reuse and caller boundaries (observed)

`materials.py#extract_tunnel_private_key_value` reads PrivateKey and collects
wrapped marker lines through closing brace; `parse_existing_tunnel_conf`
returns (None,None) if absent, otherwise requires encrypted material,
normalizes the decrypted key and derives its public key. An absent key is a
regeneration path; malformed or unauthentic existing material is not a reason
to silently generate a replacement. `material_plaintext` can accept newly
generated plaintext in memory; persisted inputs are checked by the callers.
`remember_encrypted_material` caches a single-line marker by plaintext within
the current process; `stored_key_material` reuses it or encrypts fresh. This
is not deterministic encryption and does not persist the cache across runs.
`material_file_for_tool` decrypts into a caller-owned temp dir with 0600.
Keep temp lifetime/cleanup in the caller, never expose the plaintext in docs.

`generate.py#main` separates `secrets_force` (infrastructure) and
`access_force=False`; group/client identity survives infrastructure force.
Client IP assignment is independent of private key retention. UCI, profiles
and server AWG configs are persisted encrypted; firmware/staging and exported
client profiles need separate protection. Validators can decrypt for key-pair
checks but must not log raw material. See [provisioning](provisioning.md) and
[access](access.md) for removal/retention semantics.
