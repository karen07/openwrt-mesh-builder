#!/usr/bin/env python3
"""Extract v1 configuration, materials and packages into a separate v2 overlay."""

import argparse
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.awg_model import stable_awg_v3_params
from tools.config_builder import build_config_data
from tools.config_io import load_json_config, validate_external_key_paths
from tools.identifiers import require_file_path_segment, require_linux_iface_name
from tools.layout import router_access_material_dir
from tools.link_alias_model import (
    build_exit_client_alias,
    build_exit_exit_alias,
    build_exit_reverse_client_alias,
)
from tools.link_model import exit_exit_link_pairs
from tools.materials import (
    access_key_path,
    extract_tunnel_private_key_value,
    require_encrypted_material,
    router_key_path,
    router_material_kind,
    server_key_path,
)
from tools.openvpn_model import openvpn_inline_material
from tools.secrets import b64u_decode, expand_config_path
from tools.tunnel_model import exit_hub_is_public
from tools.uci import parse_uci_block, split_uci_blocks


def checked(path: Path) -> Path:
    for node in (path, *path.parents):
        if node.is_symlink():
            raise ValueError(f"refusing symlink: {node}")
    return path


def read_optional(path: Path) -> str | None:
    checked(path)
    return path.read_text(encoding="utf-8") if path.exists() else None


def private_value(value: str, where: Path) -> str:
    require_encrypted_material(value, str(where))
    return value.strip() + "\n"


def store(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise ValueError(f"duplicate migration target: {path}")
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)


def copy(source: Path, dest: Path) -> None:
    checked(source)
    if source.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)


def migrate_packages(root: Path, dest: Path) -> bool:
    source = checked(root / "packages")
    if not source.exists():
        return False
    if not source.is_dir():
        raise ValueError(f"expected package directory: {source}")
    for path in source.rglob("*"):
        checked(path)
        if not (path.is_dir() or path.is_file()):
            raise ValueError(f"unsupported package entry: {path}")
    shutil.copytree(source, dest / "packages/cache")
    return True


def existing_master(root: Path, raw: dict) -> bytes:
    path = expand_config_path(
        raw["materials_key_path"].strip(), config_path=root / "config.json"
    )
    value = checked(path).read_text(encoding="utf-8").strip()
    match = re.fullmatch(r"OWMB_MATERIALS_KEY_V1\s*\{\s*(.*?)\s*\}", value, re.S)
    if not match:
        raise ValueError(f"invalid materials master key: {path}")
    key = b64u_decode(match.group(1))
    if len(key) != 32:
        raise ValueError(f"invalid materials master key length: {path}")
    return key


def old_cert_cn(cert: str) -> str:
    result = subprocess.run(
        ["openssl", "x509", "-noout", "-subject", "-nameopt", "RFC2253"],
        input=cert,
        text=True,
        capture_output=True,
        check=True,
    )
    match = re.search(r"CN=([^,\n]+)", result.stdout)
    if not match:
        raise ValueError("cannot determine existing OpenVPN client CN")
    return match.group(1)


def read_client(root: Path, router: str, group: dict, user: str) -> str | None:
    ovpn = group["protocol"] == "openvpn"
    kind, ext = ("openvpn", "ovpn") if ovpn else ("wireguard", "conf")
    return read_optional(
        root
        / "routers"
        / router.lower()
        / "files/etc"
        / kind
        / group["name"]
        / "clients"
        / f"{user}.{ext}"
    )


def convert_config(root: Path, raw: dict, *, demo_key: bytes | None = None) -> dict:
    if raw.get("layout_version", 1) != 1:
        raise ValueError("expected a v1 config")
    endpoints = {hub["name"]: hub["listen_ip"] for hub in raw.get("mesh_hubs", [])}
    raw["mesh_hubs"] = [
        {"name": hub["name"]}
        for hub in raw.get("mesh_hubs", [])
        if not hub.get("access_only", False)
    ]
    raw["layout_version"] = 2
    for router in raw["routers"]:
        name = router["name"]
        require_file_path_segment(name, "router name")
        if name in endpoints:
            router["public_endpoint"] = endpoints[name]
        for group in router.get("access", []):
            require_linux_iface_name(group["name"], "Access group name")
            converted = []
            net = ipaddress.IPv4Network(
                group["subnet"] if "/" in group["subnet"] else group["subnet"] + ".0/24"
            )
            for idx, user in enumerate(group["users"], start=1):
                require_file_path_segment(user, "Access user")
                existing = read_client(root, name, group, user)
                if group["protocol"] == "openvpn":
                    cert = openvpn_inline_material(existing)[1] if existing else None
                    if existing and not cert:
                        raise ValueError(f"missing client certificate: {name}/{user}")
                    value = {"cn": old_cert_cn(cert) if cert else f"client{idx}"}
                else:
                    ip = str(net.network_address + idx + 1)
                    if existing:
                        match = re.search(r"(?m)^Address\s*=\s*([^\s]+)", existing)
                        # v1 --clean may have retained only credentials.
                        if match:
                            ip = str(ipaddress.IPv4Interface(match.group(1)).ip)
                    value = {"ip": ip}
                converted.append({"name": user, **value})
            group["users"] = converted
            if group["protocol"] == "amneziawg":
                awg = group["awg"]
                link = f"access:{name}:{group['name']}"
                if "header_protection_key" not in awg:
                    key = (
                        demo_key if demo_key is not None else existing_master(root, raw)
                    )
                    msg = (
                        b"openwrt-mesh-builder:awg-header-protection:v1\0"
                        + link.encode()
                    )
                    header = base64.b64encode(
                        hmac.new(key, msg, hashlib.sha256).digest()
                    ).decode()
                else:
                    header = awg["header_protection_key"]
                auto = stable_awg_v3_params(link, header_key=header)
                for field in (
                    "header_protection_key",
                    "rekey_after_time",
                    "rekey_timeout",
                    "reject_after_time",
                    "keepalive_timeout",
                    "max_handshake_attempts",
                    "persistent_keepalive",
                ):
                    awg.setdefault(field, auto[field])
                for field in (
                    "random_trailers",
                    "disable_cookies",
                    "content_padding_addition",
                ):
                    if awg.get(field) == auto[field]:
                        awg.pop(field, None)
    return {"layout_version": 2, **raw}


def preserve_key_paths(root: Path, dest: Path, raw: dict) -> None:
    for field in ("ssh_key_dir", "secrets_key_path", "materials_key_path"):
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"config.{field} must be a non-empty path")
        if field != "ssh_key_dir":
            value = value.strip()
        path = expand_config_path(value, config_path=root / "config.json")
        # Keep absolute and home-relative spellings; anchor old relative paths.
        if not Path(os.path.expandvars(os.path.expanduser(value))).is_absolute():
            raw[field] = str(path.absolute())
    validate_external_key_paths(raw, root / "config.json")
    validate_external_key_paths(raw, dest / "config.json")


def migrate_router_material(root: Path, dest: Path, router: dict, cfg) -> None:
    name = router["name"]
    old = root / "routers" / name.lower() / "files/etc"
    text = read_optional(old / "config/network_part")
    if text:
        for block in split_uci_blocks(text):
            parsed = parse_uci_block(block)
            if not parsed or "private_key" not in parsed["options"]:
                continue
            if parsed["type"] != "interface":
                raise ValueError(f"unexpected private-key block on {name}")
            iface = parsed["name"]
            if not re.fullmatch(r"[A-Za-z0-9_]+", iface):
                raise ValueError(f"invalid interface: {iface}")
            kind = router_material_kind(
                iface,
                set(cfg.router_names),
                {hub.name for hub in cfg.exit_hubs},
                {
                    g["name"]
                    for g in router.get("access", [])
                    if g["protocol"] != "openvpn"
                },
            )
            store(
                dest / router_key_path(name, iface, kind),
                private_value(parsed["options"]["private_key"], old),
            )
    for group in router.get("access", []):
        iface = group["name"]
        if group["protocol"] == "openvpn":
            base = old / "openvpn" / iface
            target = dest / router_access_material_dir(name, iface)
            for file in ("ca.key", "ca.pem", "ca.srl"):
                source = base / "ca" / file
                if file == "ca.key" and source.exists():
                    private_value(read_optional(source), source)
                copy(source, target / "ca" / file)
            for source, output in [
                (base / "server.ovpn", target / "server"),
                *(
                    (
                        base / "clients" / f"{user['name']}.ovpn",
                        target / "clients" / user["name"],
                    )
                    for user in group["users"]
                ),
            ]:
                raw = read_optional(source)
                if raw is None:
                    continue
                _ca, cert, key = openvpn_inline_material(raw)
                if not cert or not key:
                    raise ValueError(
                        f"missing OpenVPN certificate or private key: {source}"
                    )
                store(output / "private.key", private_value(key, source))
                store(output / "cert.pem", cert)
        else:
            for user in group["users"]:
                user_name = user["name"]
                source = old / "wireguard" / iface / "clients" / f"{user_name}.conf"
                raw = read_optional(source)
                if raw is None:
                    continue
                key = extract_tunnel_private_key_value(raw)
                if not key:
                    raise ValueError(f"missing private key: {source}")
                store(
                    dest / access_key_path(name, iface, user_name),
                    private_value(key, source),
                )


def migrate_server_material(root: Path, dest: Path, cfg) -> None:
    def move(server, alias, peer, direction, peer_kind):
        source = (
            root
            / "servers"
            / server.lower()
            / "etc/amnezia/amneziawg"
            / f"{alias}.conf"
        )
        raw = read_optional(source)
        if raw is None:
            return
        key = extract_tunnel_private_key_value(raw)
        if not key:
            raise ValueError(f"missing private key: {source}")
        target = dest / server_key_path(server, peer, direction, peer_kind)
        store(target, private_value(key, source))

    for hub in cfg.exit_hubs:
        for router in cfg.router_names:
            if exit_hub_is_public(hub):
                move(
                    hub.name,
                    build_exit_client_alias(cfg, hub.name, router),
                    router,
                    "in",
                    "routers",
                )
        for mesh in cfg.mesh_hubs:
            move(
                hub.name,
                build_exit_reverse_client_alias(cfg, hub.name, mesh.name),
                mesh.name,
                "out",
                "routers",
            )
    for left, right in exit_exit_link_pairs(cfg):
        move(left, build_exit_exit_alias(cfg, left, right), right, "out", "servers")
        move(right, build_exit_exit_alias(cfg, right, left), left, "in", "servers")


def migrate_custom(root: Path, dest: Path, router: dict) -> None:
    name = router["name"].lower()
    source = root / "routers" / name / "files/etc/uci-defaults/99-firstboot-custom"
    raw = read_optional(source)
    if raw is None:
        return
    marker = re.search(r"(?m)^# Unique part up to this line\s*$", raw)
    if not marker:
        raise ValueError(f"missing customization marker: {source}")
    before = raw[: marker.start()]
    match = re.search(r"(?ms)^customization\(\)\s*\{\n(?P<body>.*?)^\}[ \t]*$", before)
    if not match:
        raise ValueError(f"missing customization block: {source}")
    body = match.group("body")
    # The v1 generator's managed blocks are stripped only by this migrator.
    body = remove_openvpn_babeld_hotplug_block(body)
    body = remove_managed_pppoe_blocks(body)
    body = remove_managed_wifi_blocks(body)
    body = re.sub(
        r"(?m)^[ \t]*# Set subnet and name[ \t]*\n"
        r"(?:[ \t]*uci -q set network\.lan\.ipaddr='[^'\n]*'\n)?"
        r"(?:[ \t]*uci -q set system\.@system\[0\]\.hostname='[^'\n]*'\n)?",
        "",
        body,
    )
    body = re.sub(
        r"(?m)^[ \t]*# Set DNS zone and DoH source address[ \t]*\n"
        r"(?:[ \t]*uci -q set https-dns-proxy\.config\.source_addr='[^'\n]*'\n)?"
        r"(?:[ \t]*uci -q set dhcp\.@dnsmasq\[0\]\.local='[^'\n]*'\n)?"
        r"(?:[ \t]*uci -q set dhcp\.@dnsmasq\[0\]\.domain='[^'\n]*'\n)?",
        "",
        body,
    )
    prefix = before[: match.start()] + before[match.end() :]
    if body.strip() in ("", "true") and prefix.strip() == "#!/bin/sh":
        return
    script = prefix.rstrip() + "\n\n" + body.strip("\n") + "\n\nuci commit\n"
    target = dest / "custom" / name / "custom.sh"
    store(target, script)
    target.chmod(0o755)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Old packages are copied to packages/cache. Move your own APKs to packages/local "
            "before updating or sanitizing. The source is not modified."
        ),
    )
    parser.add_argument("source", type=Path, help="original private v1 repository")
    parser.add_argument(
        "destination", type=Path, help="new, nonexistent overlay directory"
    )
    args = parser.parse_args()
    root = args.source.resolve()
    dest = args.destination.resolve()
    if args.destination.is_symlink() or dest.exists() or dest.is_relative_to(root):
        parser.error("destination must be nonexistent and outside source")
    try:
        raw = load_json_config(root / "config.json")
        preserve_key_paths(root, dest, raw)
        raw = convert_config(root, raw)
        cfg = build_config_data(raw)
        with tempfile.TemporaryDirectory(
            prefix=".owmb-migrate-", dir=dest.parent
        ) as tmp:
            overlay = Path(tmp) / "overlay"
            overlay.mkdir(mode=0o700)
            for router in raw["routers"]:
                migrate_router_material(root, overlay, router, cfg)
                migrate_custom(root, overlay, router)
            migrate_server_material(root, overlay, cfg)
            copied_packages = migrate_packages(root, overlay)
            store(overlay / "config.json", json.dumps(raw, indent=4) + "\n")
            overlay.rename(dest)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(f"Migration overlay: {dest}; source not modified")
    if copied_packages:
        print(
            "Old packages copied to packages/cache; move your own APKs to packages/local "
            "before updating or sanitizing."
        )


WIFI_MANAGED_COMMENT_RE = re.compile(r"^\s*#\s*Set\s+Wi-Fi\s+radio[012]\s*$")


WIFI_MANAGED_UCI_RE = re.compile(
    r"^\s*uci\s+(?:-q\s+)?(?:set|delete|add_list)\s+"
    r"wireless\.(?:radio[012]|default_radio[012])(?:\.|\b)"
)


PPPOE_MANAGED_COMMENT_RE = re.compile(
    r"^\s*#\s*Replace\s+existing\s+WAN\s+DHCP\s+with\s+PPPoE\s*$"
)


PPPOE_MANAGED_UCI_RE = re.compile(
    r"^\s*uci\s+(?:-q\s+)?set\s+network\.wan\." r"(?:proto|mtu|username|password)="
)


def build_openvpn_babeld_hotplug_block() -> str:
    return """    # Restart babeld when generated OpenVPN access interface comes up
    mkdir -p /etc/hotplug.d/iface
    cat >/etc/hotplug.d/iface/99-babeld-openvpn <<'EOF'
#!/bin/sh

[ "$ACTION" = ifup ] || exit 0
[ -n "$INTERFACE" ] || exit 0

enabled="$(uci -q get "openvpn.$INTERFACE.enabled")"
[ "$enabled" = "1" ] || exit 0

logger -t babeld "Restarting babeld due to OpenVPN ifup of $INTERFACE ($DEVICE)"
/etc/init.d/babeld restart
EOF
    chmod +x /etc/hotplug.d/iface/99-babeld-openvpn

"""


def remove_openvpn_babeld_hotplug_block(body: str) -> str:
    # Remove only the exact block that this generator writes.
    # If a user edits that hotplug snippet by hand, it stays above the marker
    # and show_unmanaged.py can report it as unmanaged instead of silently
    # hiding a broad comment-to-chmod range.
    return body.replace(build_openvpn_babeld_hotplug_block(), "")


def line_text(line: str) -> str:
    return line.rstrip("\r\n")


def line_has_open_single_quote(line: str) -> bool:
    return line_text(line).count("'") % 2 == 1


def skip_managed_pppoe_block(lines: list[str], start: int) -> int:
    i = start + 1
    in_single_quote = False

    while i < len(lines):
        text = line_text(lines[i])

        if in_single_quote:
            if line_has_open_single_quote(lines[i]):
                in_single_quote = False
            i += 1
            continue

        if not text.strip():
            i += 1
            continue

        if PPPOE_MANAGED_COMMENT_RE.match(text):
            i += 1
            continue

        if PPPOE_MANAGED_UCI_RE.match(text):
            in_single_quote = line_has_open_single_quote(lines[i])
            i += 1
            continue

        break

    return i


def remove_managed_pppoe_blocks(body: str) -> str:
    lines = body.splitlines(keepends=True)
    out: list[str] = []
    i = 0

    while i < len(lines):
        if PPPOE_MANAGED_COMMENT_RE.match(line_text(lines[i])):
            i = skip_managed_pppoe_block(lines, i)
            continue
        out.append(lines[i])
        i += 1

    return "".join(out)


def skip_managed_wifi_block(lines: list[str], start: int) -> int:
    i = start + 1
    in_single_quote = False

    while i < len(lines):
        text = line_text(lines[i])

        if in_single_quote:
            if line_has_open_single_quote(lines[i]):
                in_single_quote = False
            i += 1
            continue

        if not text.strip():
            i += 1
            continue

        if WIFI_MANAGED_COMMENT_RE.match(text):
            i += 1
            continue

        if WIFI_MANAGED_UCI_RE.match(text):
            in_single_quote = line_has_open_single_quote(lines[i])
            i += 1
            continue

        break

    return i


def remove_managed_wifi_blocks(body: str) -> str:
    lines = body.splitlines(keepends=True)
    out: list[str] = []
    i = 0

    while i < len(lines):
        if WIFI_MANAGED_COMMENT_RE.match(line_text(lines[i])):
            i = skip_managed_wifi_block(lines, i)
            continue
        out.append(lines[i])
        i += 1

    return "".join(out)


if __name__ == "__main__":
    main()
