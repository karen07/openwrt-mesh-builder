#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True

from .awg_model import awg_uci_options
from .config_model import AccessGroup, AccessPeerState, AwgOptions, ConfigData
from .default import (
    ACCESS_SERVER_HOST,
    ACCESS_SUBNET_CIDR,
    KEEPALIVE,
    PROTOCOL_AMNEZIAWG,
    PROTOCOL_OPENVPN,
    PROTOCOL_WIREGUARD,
)
from .materials import (
    access_key_path,
    public_key_from_private,
    router_key_path,
    tunnel_private_key,
)
from .net_model import host_ip_in_prefix
from .network_config import uci_block
from .openvpn_model import build_openvpn_access_interface_block
from .process import die
from .tunnel_model import mtu_uci_options


def build_access_interface_block(
    iface_name: str,
    protocol: str,
    awg: AwgOptions | None,
    server_private: str,
    server_ip4: str,
    port: int,
) -> str:
    options = {
        "proto": protocol,
        "private_key": server_private,
        "listen_port": str(port),
        "defaultroute": "0",
        **mtu_uci_options(),
    }
    if protocol == PROTOCOL_AMNEZIAWG:
        if awg is None:
            die(f"access {iface_name}: awg options are required for amneziawg")
        options.update(awg_uci_options(awg))

    return (
        uci_block(
            "interface",
            iface_name,
            options=options,
            lists={"addresses": [server_ip4]},
        )
        + "\n"
    )


def build_access_peer_block(state: AccessPeerState) -> str:
    prefix = (
        PROTOCOL_AMNEZIAWG
        if state.protocol == PROTOCOL_AMNEZIAWG
        else PROTOCOL_WIREGUARD
    )
    return (
        uci_block(
            f"{prefix}_{state.iface}",
            None,
            options={
                "public_key": state.client_public,
                "description": f"{state.user_name}.conf",
                "route_allowed_ips": "1",
                "persistent_keepalive": (
                    state.awg.persistent_keepalive
                    if state.protocol == PROTOCOL_AMNEZIAWG and state.awg is not None
                    else str(KEEPALIVE)
                ),
            },
            lists={"allowed_ips": [state.client_ip4]},
        )
        + "\n"
    )


def build_access_state(
    cfg: ConfigData,
    access_groups: dict[str, list[AccessGroup]],
    force: bool,
    verbose: bool,
) -> tuple[dict[str, str], dict[str, list[AccessPeerState]]]:
    network_blocks = {router: "" for router in access_groups}
    states_by_router: dict[str, list[AccessPeerState]] = {
        router: [] for router in access_groups
    }

    for router_name, groups in access_groups.items():
        for group in groups:
            if group.protocol == PROTOCOL_OPENVPN:
                network_blocks[router_name] += build_openvpn_access_interface_block(
                    group.name
                )
                if verbose:
                    print(
                        f"ACCESS {router_name:<8} {group.name:<12} "
                        f"name={group.name:<16} protocol=openvpn subnet={group.subnet}.0/24"
                    )
                continue

            server_ip4 = host_ip_in_prefix(
                group.subnet, ACCESS_SERVER_HOST, ACCESS_SUBNET_CIDR
            )

            server_priv = tunnel_private_key(
                router_key_path(router_name, group.name, "access"), force=force
            )

            server_pub = public_key_from_private(server_priv)

            network_blocks[router_name] += build_access_interface_block(
                group.name,
                group.protocol,
                group.awg,
                server_priv,
                server_ip4,
                group.port,
            )

            for user_name in group.users:
                client_ip4 = group.user_ips[user_name] + "/32"
                client_priv = tunnel_private_key(
                    access_key_path(router_name, group.name, user_name), force=force
                )
                client_pub = public_key_from_private(client_priv)

                state = AccessPeerState(
                    router_name=router_name,
                    iface=group.name,
                    user_name=user_name,
                    client_ip4=client_ip4,
                    server_ip4=server_ip4,
                    subnet=group.subnet,
                    port=group.port,
                    protocol=group.protocol,
                    awg=group.awg,
                    client_private=client_priv,
                    client_public=client_pub,
                    server_private=server_priv,
                    server_public=server_pub,
                )

                network_blocks[router_name] += build_access_peer_block(state)
                states_by_router[router_name].append(state)

                if verbose:
                    print(
                        f"ACCESS {router_name:<8} {group.name:<12} "
                        f"protocol={group.protocol:<10} user={user_name:<12} ip={client_ip4}"
                    )

    return network_blocks, states_by_router
