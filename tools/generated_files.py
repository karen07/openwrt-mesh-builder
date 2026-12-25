#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True

from .config_model import ConfigData, ExitHub
from .default import (
    AWG_SERVER_NETWORK_SERVICE_NAME,
    PROTOCOL_AMNEZIAWG,
    PROTOCOL_OPENVPN,
    PROTOCOL_WIREGUARD,
    REQUIRED_RELEASE_PACKAGE_NAMES,
    ROUTER_PACKAGES_DIRNAME,
    RUNTIME_DIRECT_OUT_NAME,
    RUNTIME_DIRECT_STATIC_NAME,
    RUNTIME_IPSETS_DIR,
)
from .file_ops import read
from .generate_server_runtime import SERVER_FIREWALL_FILES, server_network_paths
from .layout import (
    router_openvpn_ca_dir,
    router_openvpn_ccd_dir,
    router_openvpn_clients_dir,
    router_openvpn_root,
    router_openvpn_server_conf_path,
    router_path,
    router_wireguard_clients_dir,
    router_wireguard_root,
    server_amneziawg_dir,
    server_babeld_conf_path,
    server_exit_dir,
    server_path,
)
from .link_alias_model import (
    build_exit_client_alias,
    build_exit_exit_alias,
    build_exit_reverse_client_alias,
)
from .link_model import exit_exit_peer_names_for_hub
from .openvpn_model import openvpn_ccd_content
from .packages import read_apk_metadata
from .process import die
from .tunnel_model import exit_hub_is_public


def exit_exit_aliases_for_hub(cfg: ConfigData, hub: ExitHub) -> list[str]:
    return sorted(
        build_exit_exit_alias(cfg, hub.name, peer_name)
        for peer_name in exit_exit_peer_names_for_hub(cfg, hub)
    )


def exit_direct_aliases_for_hub(cfg: ConfigData, hub: ExitHub) -> list[str]:
    if not exit_hub_is_public(hub):
        return []
    return [build_exit_client_alias(cfg, hub.name, name) for name in cfg.router_names]


def exit_reverse_aliases_for_hub(cfg: ConfigData, hub: ExitHub) -> list[str]:
    return [
        build_exit_reverse_client_alias(cfg, hub.name, mesh_hub.name)
        for mesh_hub in cfg.mesh_hubs
    ]


def exit_server_aliases_for_hub(cfg: ConfigData, hub: ExitHub) -> list[str]:
    return sorted(
        set(exit_direct_aliases_for_hub(cfg, hub))
        | set(exit_reverse_aliases_for_hub(cfg, hub))
        | set(exit_exit_aliases_for_hub(cfg, hub))
    )


def validate_generated_files_exist(cfg: ConfigData) -> None:
    for router_name in cfg.router_names:
        for kind in ("network", "firewall", "babeld", "bootstrap"):
            path = router_path(cfg, router_name, kind)
            if not path.exists():
                die(f"missing generated file: {path}")

        expected_wg_ifaces = {
            g.name
            for g in cfg.access.get(router_name, [])
            if g.protocol in {PROTOCOL_WIREGUARD, PROTOCOL_AMNEZIAWG}
        }
        wg_root = router_wireguard_root(cfg, router_name)
        if wg_root.exists():
            actual_wg_ifaces = {p.name for p in wg_root.iterdir() if p.is_dir()}
            stale = actual_wg_ifaces - expected_wg_ifaces
            if stale:
                die(
                    f"{wg_root}: stale WireGuard access dirs: "
                    f"{', '.join(sorted(stale))}"
                )

        expected_ovpn_ifaces = {
            g.name
            for g in cfg.access.get(router_name, [])
            if g.protocol == PROTOCOL_OPENVPN
        }
        ovpn_root = router_openvpn_root(cfg, router_name)
        if ovpn_root.exists():
            actual_ovpn_ifaces = {p.name for p in ovpn_root.iterdir() if p.is_dir()}
            stale = actual_ovpn_ifaces - expected_ovpn_ifaces
            if stale:
                die(
                    f"{ovpn_root}: stale OpenVPN access dirs: "
                    f"{', '.join(sorted(stale))}"
                )

        for group in cfg.access.get(router_name, []):
            if group.protocol in {PROTOCOL_WIREGUARD, PROTOCOL_AMNEZIAWG}:
                clients_dir = router_wireguard_clients_dir(cfg, router_name, group.name)
                expected_files = {f"{user}.conf" for user in group.users}
                if not clients_dir.exists():
                    die(f"missing generated WG-like clients dir: {clients_dir}")
                actual_files = {p.name for p in clients_dir.iterdir() if p.is_file()}
                stale = actual_files - expected_files
                if stale:
                    die(
                        f"{clients_dir}: stale WG-like client files: "
                        f"{', '.join(sorted(stale))}"
                    )
                for filename in expected_files:
                    path = clients_dir / filename
                    if not path.exists():
                        die(f"missing generated WG-like client config: {path}")

            elif group.protocol == PROTOCOL_OPENVPN:
                for path in (
                    router_openvpn_ca_dir(router_name, group.name) / "ca.pem",
                    router_openvpn_server_conf_path(cfg, router_name, group.name),
                ):
                    if not path.exists():
                        die(f"missing generated OpenVPN file: {path}")

                ccd_dir = router_openvpn_ccd_dir(cfg, router_name, group.name)
                if (
                    ccd_dir.is_symlink()
                    or not ccd_dir.is_dir()
                    or ccd_dir.stat().st_mode & 0o777 != 0o755
                ):
                    die(f"{ccd_dir}: expected OpenVPN CCD directory with mode 0755")
                expected_cns = set(group.user_cns.values())
                if {p.name for p in ccd_dir.iterdir()} != expected_cns:
                    die(f"{ccd_dir}: CCD entries do not match configured CNs")
                expected_ccd = {
                    group.user_cns[user_name]: openvpn_ccd_content(group, user_name)
                    for user_name in group.users
                }
                for path in ccd_dir.iterdir():
                    if (
                        path.is_symlink()
                        or not path.is_file()
                        or read(path) != expected_ccd[path.name]
                        or path.stat().st_mode & 0o777 != 0o644
                    ):
                        die(
                            f"{path}: expected regular CCD file with mode 0644 "
                            "and the configured ifconfig-push content"
                        )

                clients_dir = router_openvpn_clients_dir(cfg, router_name, group.name)
                expected_files = {f"{user}.ovpn" for user in group.users}
                if not clients_dir.exists():
                    die(f"missing generated OpenVPN clients dir: {clients_dir}")
                actual_files = {p.name for p in clients_dir.iterdir() if p.is_file()}
                stale = actual_files - expected_files
                if stale:
                    die(
                        f"{clients_dir}: stale OpenVPN client files: "
                        f"{', '.join(sorted(stale))}"
                    )
                for filename in expected_files:
                    path = clients_dir / filename
                    if not path.exists():
                        die(f"missing generated OpenVPN client config: {path}")

    for hub in cfg.exit_hubs:
        root = server_exit_dir(hub.name)
        unexpected = sorted(
            p.name for p in root.iterdir() if p.name not in ("etc", "root")
        )
        if unexpected:
            die(f"{root}: unexpected server tree entries: {unexpected}")

        aliases = exit_server_aliases_for_hub(cfg, hub)
        for path in (
            server_babeld_conf_path(hub.name),
            server_path(hub.name, "etc", "awg-server.env"),
            *(
                server_path(hub.name, "etc", "openwrt-mesh", filename)
                for filename in SERVER_FIREWALL_FILES
            ),
            *(
                server_path(hub.name, "etc", filename)
                for filename in server_network_paths(aliases)
            ),
            server_path(hub.name, "etc", "update-ipsets.env"),
            server_exit_dir(hub.name)
            / RUNTIME_IPSETS_DIR.lstrip("/")
            / RUNTIME_DIRECT_STATIC_NAME,
            server_exit_dir(hub.name)
            / RUNTIME_IPSETS_DIR.lstrip("/")
            / RUNTIME_DIRECT_OUT_NAME,
            server_path(
                hub.name,
                "etc",
                "systemd",
                "system",
                AWG_SERVER_NETWORK_SERVICE_NAME,
            ),
            server_path(hub.name, "root", ".ssh", "authorized_keys"),
        ):
            if not path.exists():
                die(f"missing generated Exit hub server file: {path}")

        server_dir = server_amneziawg_dir(hub.name)
        expected_files = {
            f"{alias}.conf" for alias in exit_server_aliases_for_hub(cfg, hub)
        }
        if not server_dir.exists():
            die(f"missing generated Exit hub server config dir: {server_dir}")
        actual_files = {p.name for p in server_dir.iterdir() if p.is_file()}
        stale = actual_files - expected_files
        if stale:
            die(
                f"{server_dir}: stale Exit hub server client configs: "
                f"{', '.join(sorted(stale))}"
            )
        for filename in expected_files:
            path = server_dir / filename
            if not path.exists():
                die(f"missing generated Exit hub client server config: {path}")


def validate_router_packages(cfg: ConfigData) -> None:
    required = set(REQUIRED_RELEASE_PACKAGE_NAMES)
    for router_name in cfg.router_names:
        router = cfg.router_by_name[router_name]
        profile = cfg.device_profiles[router.device_profile]
        packages_dir = router.path / ROUTER_PACKAGES_DIRNAME
        if not packages_dir.is_dir():
            die(f"missing generated packages directory: {packages_dir}")

        names: set[str] = set()
        for path in sorted(packages_dir.iterdir()):
            if path.is_symlink() or not path.is_file() or path.suffix != ".apk":
                die(f"unexpected generated package entry: {path}")
            meta = read_apk_metadata(path)
            if meta.arch not in {profile.arch, "noarch"}:
                die(
                    f"{path}: bad generated package arch {meta.arch!r}; "
                    f"expected {profile.arch!r} or noarch"
                )
            if meta.name in names:
                die(f"duplicate generated package {meta.name!r} in {packages_dir}")
            names.add(meta.name)

        missing = sorted(required - names)
        if missing:
            die(
                f"{packages_dir}: missing required release package(s): "
                + ", ".join(missing)
            )
