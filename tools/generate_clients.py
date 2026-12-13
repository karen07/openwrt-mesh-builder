#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True

from .access_model import router_public_host_for_access
from .awg_model import awg_conf_lines
from .config_exit_model import lan_subnet_prefix
from .config_model import AccessGroup, AccessPeerState, AwgOptions, ConfigData
from .default import (
    DEFAULT_ALLOWED_IPS_TEXT,
    KEEPALIVE,
    PROTOCOL_AMNEZIAWG,
    PROTOCOL_OPENVPN,
    TUNNEL_MTU,
)
from .file_ops import read, rm, write
from .layout import (
    router_openvpn_ca_dir,
    router_openvpn_ccd_dir,
    router_openvpn_clients_dir,
    router_path,
    router_wireguard_clients_dir,
    router_wireguard_iface_dir,
)
from .materials import stored_key_material
from .openvpn_model import (
    build_openvpn_client_conf,
    ensure_openvpn_client_material,
    ensure_openvpn_server_conf,
    render_openvpn_uci_text,
)


def update_openvpn_uci(
    cfg: ConfigData,
    router_name: str,
    groups: list[AccessGroup],
    extra_blocks: list[str] | None = None,
) -> None:
    path = router_path(cfg, router_name, "openvpn_uci")
    ovpn_groups = [g for g in groups if g.protocol == PROTOCOL_OPENVPN]
    text = render_openvpn_uci_text(ovpn_groups, extra_blocks=extra_blocks)
    if not text:
        rm(path)
        return
    write(path, text)


def generate_openvpn_access(cfg: ConfigData, force: bool, verbose: bool) -> None:
    for router_name, groups in cfg.access.items():
        ovpn_groups = [g for g in groups if g.protocol == PROTOCOL_OPENVPN]

        for group in ovpn_groups:
            ensure_openvpn_server_conf(
                cfg,
                router_name,
                group,
                dns_ip=f"{lan_subnet_prefix(cfg, router_name)}.1",
                force=force,
            )

            ccd_dir = router_openvpn_ccd_dir(cfg, router_name, group.name)
            ccd_dir.mkdir(parents=True, exist_ok=True)
            ccd_dir.chmod(0o755)
            for cn in group.user_cns.values():
                path = ccd_dir / cn
                write(path, "")
                path.chmod(0o644)

            if verbose:
                print(
                    f"OPENVPN {router_name:<8} iface={group.name:<16} "
                    f"port={group.port:<5} subnet={group.subnet}.0/24"
                )


def generate_openvpn_client_files(cfg: ConfigData, force: bool, verbose: bool) -> None:
    for router_name, groups in cfg.access.items():
        for group in groups:
            if group.protocol != PROTOCOL_OPENVPN:
                continue

            ca_pem = router_openvpn_ca_dir(cfg, router_name, group.name) / "ca.pem"
            remote_host = router_public_host_for_access(cfg, router_name)
            clients_dir = router_openvpn_clients_dir(cfg, router_name, group.name)
            clients_dir.mkdir(parents=True, exist_ok=True)

            for user_name in group.users:
                key_text, cert_text = ensure_openvpn_client_material(
                    cfg=cfg,
                    router_name=router_name,
                    iface_name=group.name,
                    user_name=user_name,
                    cn=group.user_cns[user_name],
                    force=force,
                )

                write(
                    clients_dir / f"{user_name}.ovpn",
                    build_openvpn_client_conf(
                        remote_host=remote_host,
                        remote_port=group.port,
                        ca_pem_text=read(ca_pem),
                        cert_pem_text=cert_text,
                        key_pem_text=key_text,
                    ),
                )

                if verbose:
                    print(
                        f"OPENVPN-CLIENT {router_name:<8} iface={group.name:<16} "
                        f"user={user_name:<12} remote={remote_host}:{group.port}"
                    )


# ============================================================
# ACCESS WG-LIKE CLIENT FILE HELPERS
# ============================================================


def build_wireguard_client_conf(
    client_private: str,
    client_ip4: str,
    server_public: str,
    remote_host: str,
    remote_port: int,
    dns_ip: str,
    awg: AwgOptions | None = None,
) -> str:
    awg_text = ""
    if awg is not None:
        awg_text = "".join(f"{line}\n" for line in awg_conf_lines(awg))

    return (
        "[Interface]\n"
        f"PrivateKey = {stored_key_material(client_private)}\n"
        f"Address = {client_ip4}\n"
        f"DNS = {dns_ip}\n"
        + (f"MTU = {TUNNEL_MTU}\n" if TUNNEL_MTU is not None else "")
        + awg_text
        + "\n"
        "[Peer]\n"
        f"PublicKey = {server_public}\n"
        f"Endpoint = {remote_host}:{remote_port}\n"
        f"AllowedIPs = {DEFAULT_ALLOWED_IPS_TEXT}\n"
        f"PersistentKeepalive = {awg.persistent_keepalive if awg is not None else KEEPALIVE}\n"
    )


def generate_wireguard_client_files(
    cfg: ConfigData,
    states_by_router: dict[str, list[AccessPeerState]],
    verbose: bool,
) -> None:
    for router_name, states in states_by_router.items():
        states_by_iface: dict[str, list[AccessPeerState]] = {
            g.name: []
            for g in cfg.access[router_name]
            if g.protocol != PROTOCOL_OPENVPN
        }
        for st in states:
            states_by_iface.setdefault(st.iface, []).append(st)

        for iface_name, iface_states in states_by_iface.items():
            iface_dir = router_wireguard_iface_dir(cfg, router_name, iface_name)
            clients_dir = router_wireguard_clients_dir(cfg, router_name, iface_name)
            clients_dir.mkdir(parents=True, exist_ok=True)

            remote_host = router_public_host_for_access(cfg, router_name)
            dns_ip = f"{lan_subnet_prefix(cfg, router_name)}.1"

            for st in iface_states:
                write(
                    clients_dir / f"{st.user_name}.conf",
                    build_wireguard_client_conf(
                        client_private=st.client_private,
                        client_ip4=st.client_ip4,
                        server_public=st.server_public,
                        remote_host=remote_host,
                        remote_port=st.port,
                        dns_ip=dns_ip,
                        awg=st.awg,
                    ),
                )

                if verbose:
                    label = (
                        "AWG-CLIENT"
                        if st.protocol == PROTOCOL_AMNEZIAWG
                        else "WG-CLIENT"
                    )
                    print(
                        f"{label} {router_name:<8} iface={iface_name:<16} "
                        f"user={st.user_name:<12} remote={remote_host}:{st.port} "
                        f"dir={iface_dir}"
                    )
