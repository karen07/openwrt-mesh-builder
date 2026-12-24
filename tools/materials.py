#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import os
import re
from pathlib import Path

from .config_model import ConfigData
from .default import MATERIALS_ROOT, OWMB_ENC_MATERIAL_MARKER, PROTOCOL_OPENVPN
from .file_ops import has_any_owmb_marker, read, write
from .layout import router_access_material_dir
from .link_model import (
    client_iface_name_for_target,
    exit_exit_link_pairs,
    exit_in_iface_name,
    exit_out_iface_name,
    mesh_link_specs,
    mesh_server_iface_name_for_target,
)
from .process import die
from .secrets import decrypt_value as decrypt_owmb_value
from .secrets import encrypt_material_value
from .tunnel_model import exit_hub_is_public, router_is_public_mesh_hub
from .wg_keys import (
    derive_public_key,
    generate_private_key,
    normalize_private_key,
)

PRIVATE_KEY_LINE_RE = re.compile(r"(?m)^\s*PrivateKey\s*=\s*(.*?)\s*$")
ENC_MATERIAL_RE = re.compile(
    rf"^\s*{re.escape(OWMB_ENC_MATERIAL_MARKER)}\s*\{{\s*"
    r"([A-Za-z0-9_\-\s]+?)\s*\}\s*$",
    re.S,
)

_ENCRYPTED_MATERIAL_BY_PLAINTEXT: dict[str, str] = {}


def remember_encrypted_material(value: str, plaintext: str) -> None:
    marker = value.strip()
    if "\n" in marker or "\r" in marker:
        return
    if ENC_MATERIAL_RE.fullmatch(marker):
        _ENCRYPTED_MATERIAL_BY_PLAINTEXT.setdefault(plaintext, marker)


def extract_tunnel_private_key_value(text: str) -> str | None:
    m = PRIVATE_KEY_LINE_RE.search(text)
    if not m:
        return None

    value = m.group(1).strip()
    if not value:
        return None

    # WireGuard-style config values are normally single-line, but OWMB markers
    # may be wrapped. Collect the full marker before decrypting its key.
    if has_any_owmb_marker(value) and "}" not in value:
        tail = text[m.end() :]
        extra: list[str] = []
        for line in tail.splitlines():
            extra.append(line)
            if "}" in line:
                break
        value = "\n".join([value, *extra]).strip()

    return value


def require_encrypted_material(value: str, where: str) -> None:
    if not isinstance(value, str) or not ENC_MATERIAL_RE.fullmatch(value.strip()):
        die(f"{where}: expected {OWMB_ENC_MATERIAL_MARKER} encrypted key material")


def wireguard_private_key_plaintext(value: str) -> str:
    try:
        return normalize_private_key(material_plaintext(value))
    except ValueError as e:
        die(f"bad WireGuard private key material: {e}")


def material_plaintext(value: str) -> str:
    # Standalone OWMB material values are often read from inline config blocks
    # with an artificial trailing newline added by extract_inline_block(). Strip
    # marker surrounding whitespace before decrypting so repeated OpenVPN runs do
    # not add one more newline to the decrypted private key on every generation.
    if has_any_owmb_marker(value):
        require_encrypted_material(value, "key material")
        plain = decrypt_owmb_value(value.strip())
        remember_encrypted_material(value, plain)
        return plain
    return value


def stored_key_material(value: str) -> str:
    # Newly generated plaintext keys are encrypted on output. Existing stored
    # keys must already use the only supported encrypted material format.
    plain = material_plaintext(value)
    cached_marker = _ENCRYPTED_MATERIAL_BY_PLAINTEXT.get(plain)
    if cached_marker is not None:
        return cached_marker
    marker = encrypt_material_value(plain)
    remember_encrypted_material(marker, plain)
    return marker


def write_material_file(path: Path, plaintext: str) -> None:
    write(path, f"{stored_key_material(plaintext).rstrip()}\n")


def material_file_for_tool(path: Path, tmp_dir: Path, name: str) -> Path:
    source = read(path)
    require_encrypted_material(source, str(path))
    plain = material_plaintext(source)
    out = tmp_dir / name
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(plain)
    return out


def gen_private_key() -> str:
    return generate_private_key()


def public_key_from_private(private_key: str) -> str:
    return derive_public_key(wireguard_private_key_plaintext(private_key))


def router_key_path(router: str, iface: str, peer_kind: str) -> Path:
    if peer_kind == "access":
        return router_access_material_dir(router, iface) / "server.key"
    return MATERIALS_ROOT / "routers" / router.lower() / peer_kind / f"{iface}.key"


def router_material_kind(
    iface: str, router_names: set[str], server_names: set[str], access_names: set[str]
) -> str:
    kinds = []
    if iface in access_names:
        kinds.append("access")
    if iface.endswith(("In", "Out")):
        peer = iface[:-2] if iface.endswith("In") else iface[:-3]
        if peer in router_names:
            kinds.append("routers")
        if peer in server_names:
            kinds.append("servers")
    if len(kinds) != 1:
        raise ValueError(f"unknown or ambiguous router key interface: {iface}")
    return kinds[0]


def access_key_path(router: str, iface: str, user: str) -> Path:
    return router_access_material_dir(router, iface) / "clients" / f"{user}.key"


def server_key_path(server: str, peer: str, direction: str, peer_kind: str) -> Path:
    return (
        MATERIALS_ROOT
        / "servers"
        / server.lower()
        / peer_kind
        / f"{peer}-{direction}.key"
    )


def _add_parent_dirs(path: Path, dirs: set[Path]) -> None:
    parent = path.parent
    while parent == MATERIALS_ROOT or MATERIALS_ROOT in parent.parents:
        dirs.add(parent)
        if parent == MATERIALS_ROOT:
            break
        parent = parent.parent


def _expected_material_paths(cfg: ConfigData) -> tuple[set[Path], set[Path]]:
    files: set[Path] = set()
    dirs: set[Path] = {
        MATERIALS_ROOT,
        MATERIALS_ROOT / "routers",
        MATERIALS_ROOT / "servers",
    }
    for router in cfg.routers:
        root = MATERIALS_ROOT / "routers" / router.slug
        dirs.update({root, root / "routers", root / "servers", root / "access"})
    for hub in cfg.exit_hubs:
        root = MATERIALS_ROOT / "servers" / hub.name.lower()
        dirs.update({root, root / "routers", root / "servers"})

    def add_file(path: Path) -> None:
        files.add(path)
        _add_parent_dirs(path, dirs)

    for hub_name, target_name in mesh_link_specs(cfg):
        add_file(
            router_key_path(
                hub_name,
                mesh_server_iface_name_for_target(target_name),
                "routers",
            )
        )
        add_file(
            router_key_path(
                target_name,
                client_iface_name_for_target(cfg, target_name, hub_name),
                "routers",
            )
        )
    for hub in cfg.exit_hubs:
        for router in cfg.routers:
            if exit_hub_is_public(hub):
                add_file(
                    router_key_path(
                        router.name, exit_out_iface_name(hub.name), "servers"
                    )
                )
                add_file(server_key_path(hub.name, router.name, "in", "routers"))
            if router_is_public_mesh_hub(cfg, router.name):
                add_file(
                    router_key_path(
                        router.name, exit_in_iface_name(hub.name), "servers"
                    )
                )
                add_file(server_key_path(hub.name, router.name, "out", "routers"))
    for left_name, right_name in exit_exit_link_pairs(cfg):
        add_file(server_key_path(left_name, right_name, "out", "servers"))
        add_file(server_key_path(right_name, left_name, "in", "servers"))
    for router in cfg.routers:
        for group in cfg.access.get(router.name, []):
            base = router_access_material_dir(router.name, group.name)
            if group.protocol == PROTOCOL_OPENVPN:
                add_file(base / "ca" / "ca.key")
                add_file(base / "ca" / "ca.pem")
                add_file(base / "ca" / "ca.srl")
                add_file(base / "server" / "private.key")
                add_file(base / "server" / "cert.pem")
                dirs.add(base / "clients")
                for user in group.users:
                    add_file(base / "clients" / user / "private.key")
                    add_file(base / "clients" / user / "cert.pem")
            else:
                add_file(router_key_path(router.name, group.name, "access"))
                for user in group.users:
                    add_file(access_key_path(router.name, group.name, user))
    return files, dirs


def validate_material_layout(cfg: ConfigData) -> None:
    if MATERIALS_ROOT.is_symlink():
        die(
            f"unexpected material path: {MATERIALS_ROOT}; "
            "remove or migrate before generation"
        )
    if MATERIALS_ROOT.exists() and not MATERIALS_ROOT.is_dir():
        die(f"expected material directory: {MATERIALS_ROOT}")
    if not MATERIALS_ROOT.is_dir():
        return
    expected_files, expected_dirs = _expected_material_paths(cfg)
    unexpected: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(MATERIALS_ROOT, followlinks=False):
        dirnames.sort()
        base = Path(dirpath)
        for name in sorted(dirnames + filenames):
            path = base / name
            if path.is_symlink():
                unexpected.append(path)
            elif path.is_dir():
                if path not in expected_dirs:
                    unexpected.append(path)
            elif path.is_file():
                if path not in expected_files:
                    unexpected.append(path)
            else:
                unexpected.append(path)
    if unexpected:
        paths = ", ".join(str(path) for path in sorted(unexpected))
        die(
            f"unexpected material path: {paths}; " "remove or migrate before generation"
        )


def tunnel_private_key(path: Path, *, force: bool = False) -> str:
    if path.exists() and not force:
        value = read(path)
        require_encrypted_material(value, str(path))
        return wireguard_private_key_plaintext(value)
    private = gen_private_key()
    write_material_file(path, private)
    return private
