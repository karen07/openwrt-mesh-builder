#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import re
import shutil
from pathlib import Path

from .change_report import log_change
from .config_exit_model import server_client_networks, server_exit_subnets
from .config_model import ConfigData, ExitHub, RouterExitState
from .default import (
    BABELD_TUNNEL_TYPE,
    DIRECT_CIDR_OVER_COVERAGE,
    IPIP_SERVER_IFACE,
    NODE_SERVER_IFACE,
    ROUTER_EXAMPLE_DIR,
    RUNTIME_DIRECT_OUT_NAME,
    RUNTIME_DIRECT_STATIC_NAME,
    RUNTIME_IPSETS_DIR,
    SERVER_ENV_IPSET_NAME,
    SERVER_ROOT,
    SERVER_ROUTE_PROBE_IP,
    SERVER_TEMPLATE_DIR,
    SERVER_TEMPLATE_NAME,
    UPDATE_IPSETS_CURL_CONNECT_TIMEOUT,
    UPDATE_IPSETS_CURL_MAX_TIME,
    UPDATE_IPSETS_CURL_RETRY,
    URL_IPINFO_LITE_CSV_GZ,
    URL_IPVERSE_ASN,
)
from .file_ops import cp_tree, rm
from .layout import (
    server_amneziawg_dir,
    server_babeld_conf_remote_path,
    server_client_conf_path,
    server_dir_name,
    server_exit_dir,
    server_path,
)
from .net_model import exit_ipip_endpoint_addr4, exit_node_addr4
from .process import die
from .stable_model import stable_babel_intervals
from .tunnel_model import ipip_mtu_value


def build_server_babeld_conf(
    hub: ExitHub,
    states: list[RouterExitState],
    exit_exit_aliases: list[str],
) -> str:
    ifaces = sorted({st.client_alias for st in states} | set(exit_exit_aliases))
    lines = []
    for iface in ifaces:
        hello_interval, update_interval = stable_babel_intervals(hub.name, iface)
        lines.append(
            f"interface {iface} type {BABELD_TUNNEL_TYPE} "
            f"hello-interval {hello_interval} "
            f"update-interval {update_interval}"
        )
    lines += [
        "",
        "install allow",
        "",
        f"redistribute if {NODE_SERVER_IFACE} allow",
        f"redistribute if {IPIP_SERVER_IFACE} allow",
        "redistribute local deny",
        "",
    ]
    return "\n".join(lines).lstrip("\n")


def shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def traffic_ranges(cfg: ConfigData) -> str:
    return " ".join(
        sorted(
            {
                str(network.supernet(new_prefix=16))
                for network in server_client_networks(cfg)
            }
        )
    )


def build_server_env(
    cfg: ConfigData,
    hub: ExitHub,
    states: list[RouterExitState],
    exit_exit_aliases: list[str],
) -> str:
    service_names = sorted(
        {f"awg-quick@{st.client_alias}.service" for st in states}
        | {f"awg-quick@{alias}.service" for alias in exit_exit_aliases}
    )
    awg_services = " ".join(service_names)

    values = {
        "SERVER_NAME": hub.name,
        "NODE_ADDR4": exit_node_addr4(hub),
        "NODE_IFACE": NODE_SERVER_IFACE,
        "IPIP_IFACE": IPIP_SERVER_IFACE,
        "IPIP_ADDR4": exit_ipip_endpoint_addr4(hub),
        "EXIT_SUBNETS": server_exit_subnets(cfg),
        "TRAFFIC_RANGES": traffic_ranges(cfg),
        "IPSET_NAME": SERVER_ENV_IPSET_NAME,
        "ROUTE_PROBE_IP": SERVER_ROUTE_PROBE_IP,
        "AWG_SERVICES": awg_services,
        "BABELD_CONF": server_babeld_conf_remote_path(hub.name),
    }

    lines = [
        "",
        "# Runtime settings consumed by awg-server.sh.",
    ]
    for key, value in values.items():
        lines.append(f"{key}={shell_quote(value)}")
    lines.append("")
    return "\n".join(lines)


def reconcile_server_dirs(keep_exit_names: set[str]) -> None:
    SERVER_ROOT.mkdir(parents=True, exist_ok=True)
    protected = {server_dir_name(name) for name in keep_exit_names}
    protected.add(SERVER_TEMPLATE_NAME)

    for child in SERVER_ROOT.iterdir():
        if child.is_dir() and child.name not in protected:
            rm(child)


def ensure_server_layout(exit_name: str) -> None:
    dst = server_exit_dir(exit_name)
    if not dst.exists():
        if not SERVER_TEMPLATE_DIR.is_dir():
            die(f"missing server example directory: {SERVER_TEMPLATE_DIR}")
        log_change(f"Creating {dst} from {SERVER_TEMPLATE_DIR}")
        shutil.copytree(SERVER_TEMPLATE_DIR, dst, copy_function=shutil.copy2)
    else:
        cp_tree(SERVER_TEMPLATE_DIR, dst)

    for p in (
        server_path(exit_name, "etc"),
        server_amneziawg_dir(exit_name),
        server_exit_dir(exit_name) / RUNTIME_IPSETS_DIR.lstrip("/"),
        server_path(exit_name, "etc", "systemd", "system"),
    ):
        p.mkdir(parents=True, exist_ok=True)

    update_src = ROUTER_EXAMPLE_DIR / "files/etc/scripts/update-ipsets.sh"
    update_dst = server_path(exit_name, "etc", "scripts", "update-ipsets.sh")
    if not update_src.is_file():
        die(f"missing shared update-ipsets.sh: {update_src}")
    update_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(update_src, update_dst)


def remove_stale_server_amneziawg_confs(exit_name: str, keep_aliases: set[str]) -> None:
    conf_dir = server_amneziawg_dir(exit_name)
    conf_dir.mkdir(parents=True, exist_ok=True)
    keep_files = {f"{alias}.conf" for alias in keep_aliases}

    for child in conf_dir.iterdir():
        if (
            child.is_file()
            and child.name.endswith(".conf")
            and child.name not in keep_files
        ):
            rm(child)


SERVER_FIREWALL_FILES = ("iptables.rules", "ip6tables.rules", "nat.rules")
SERVER_NETWORK_FILES = (
    "systemd/network/00-owmb-node.netdev",
    "systemd/network/00-owmb-node.network",
    "systemd/network/00-owmb-ipip.netdev",
    "systemd/network/00-owmb-ipip.network",
    "systemd/network/00-owmb-awg.network",
    "openwrt-mesh/sysctl.conf",
    "systemd/system/owmb-babeld.service",
    "systemd/system/owmb-mesh.target",
)


def server_network_paths(aliases):
    return (
        *SERVER_NETWORK_FILES,
        *(
            f"systemd/system/awg-quick@{alias}.service.d/owmb-mesh.conf"
            for alias in sorted(aliases)
        ),
    )


def build_server_network_files(hub: ExitHub, aliases: set[str]) -> dict[str, str]:
    node = NODE_SERVER_IFACE
    ipip = IPIP_SERVER_IFACE
    addr = exit_ipip_endpoint_addr4(hub)
    local = addr.split("/")[0]
    mtu = ipip_mtu_value()
    babel = server_babeld_conf_remote_path(hub.name)
    pidfile = f"/run/{Path(babel).stem}.pid"
    network_service = "awg-server-network.service"
    target = "owmb-mesh.target"
    services = [f"awg-quick@{alias}.service" for alias in sorted(aliases)]

    def network(iface, address):
        return (
            f"[Match]\nName={iface}\n\n"
            "[Link]\nActivationPolicy=manual\nRequiredForOnline=no\n\n"
            "[Network]\nConfigureWithoutCarrier=yes\nLinkLocalAddressing=no\n"
            f"IPv6AcceptRA=no\nAddress={address}\n"
        )

    ipip_netdev = f"[NetDev]\nName={ipip}\nKind=ipip\n"
    if mtu is not None:
        ipip_netdev += f"MTUBytes={mtu}\n"
    ipip_netdev += f"\n[Tunnel]\nLocal={local}\nRemote=any\nTTL=64\nIndependent=yes\n"
    # awg-quick owns its links. Prevent a host-wide wildcard .network from matching them.
    awg_network = "[Match]\n" + "".join(f"Name={alias}\n" for alias in sorted(aliases))
    if not aliases:
        awg_network += "Name=!*\n"
    awg_network += "\n[Link]\nUnmanaged=yes\n"
    dependencies = f"Requires={network_service}\nAfter={network_service}\n"
    dependencies += "".join(f"Wants={unit}\nAfter={unit}\n" for unit in services)
    babel_unit = (
        "[Unit]\nDescription=Mesh Babel routing daemon\n"
        f"PartOf={target}\n{dependencies}\n"
        "[Service]\nType=exec\n"
        f"ExecStart=/usr/sbin/babeld -I {pidfile} -c {babel}\n"
        "Restart=on-failure\nRestartSec=5s\nTimeoutStopSec=10s\n"
    )
    mesh_target = (
        "[Unit]\nDescription=OpenWrt mesh EXIT\n"
        f"Requires={network_service}\nRequires=owmb-babeld.service\n"
        + "".join(f"Wants={unit}\n" for unit in services)
        + "Wants=exit-direct-guard.timer mesh-traffic.timer\n"
        "\n[Install]\nWantedBy=multi-user.target\n"
    )
    contents = (
        f"[NetDev]\nName={node}\nKind=dummy\n",
        network(node, exit_node_addr4(hub)),
        ipip_netdev,
        network(ipip, addr),
        awg_network,
        "net.ipv4.ip_forward = 1\n",
        babel_unit,
        mesh_target,
    )
    files = dict(zip(SERVER_NETWORK_FILES, contents))
    for unit in services:
        files[f"systemd/system/{unit}.d/owmb-mesh.conf"] = (
            f"[Unit]\nRequires={network_service}\nAfter={network_service}\nPartOf={target}\n"
            "\n[Service]\n"
            "ExecStart=\n"
            "ExecStart=/usr/bin/flock /run/lock/owmb-awg.lock /usr/bin/awg-quick up %i\n"
            "ExecStop=\n"
            "ExecStop=/usr/bin/flock /run/lock/owmb-awg.lock /usr/bin/awg-quick down %i\n"
        )
    return files


def build_server_firewall(
    cfg: ConfigData, hub: ExitHub, aliases: set[str]
) -> dict[str, str]:
    """Factor common rules without broad interface patterns or broad client supernets."""
    input_chain = "AWG_SERVER_INPUT"
    input_mesh = "AWG_SERVER_IN_MESH"
    forward = "AWG_SERVER_FORWARD"
    mesh_chain = "AWG_SERVER_MESH"
    tx = "AWG_SERVER_TX"
    rx = "AWG_SERVER_RX"
    rx_lan = "AWG_SERVER_RX_LAN"
    nat_chain = "AWG_SERVER_NAT"
    wan = "@WAN@"
    ipip = IPIP_SERVER_IFACE
    local = exit_ipip_endpoint_addr4(hub).split("/")[0]
    ifaces = sorted(aliases)
    subnets = server_exit_subnets(cfg).split()
    ranges = traffic_ranges(cfg).split()

    def table(name: str, *chains: str) -> list[str]:
        return [f"*{name}", *(f":{chain} - [0:0]" for chain in chains)]

    v4 = table("filter", input_chain, input_mesh, forward, mesh_chain, tx, rx, rx_lan)
    v6 = table("filter", input_chain, input_mesh)
    nat = table("nat", nat_chain)
    for rules in (v4, v6):
        for iface in ifaces:
            rules.append(f"-A {input_chain} -i {iface} -j {input_mesh}")
        rules.extend(
            [
                f"-A {input_mesh} -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT",
                f"-A {input_mesh} -p udp --dport 6696 -j ACCEPT",
            ]
        )
    v4.extend(
        [
            f"-A {input_mesh} -p 4 -d {local} -j ACCEPT",
            f"-A {input_mesh} -p tcp --dport 22 -j ACCEPT",
            f"-A {input_mesh} -p tcp --dport 5201 -j ACCEPT",
            f"-A {input_mesh} -p udp --dport 5201 -j ACCEPT",
            f"-A {input_mesh} -p icmp -j ACCEPT",
        ]
    )
    v6.append(f"-A {input_mesh} -p ipv6-icmp -j ACCEPT")

    # The generated AWG files are the authoritative listen-port values.
    for iface in ifaces:
        path = server_client_conf_path(hub.name, iface)
        match = re.search(r"^ListenPort\s*=\s*(\d+)\s*$", path.read_text(), re.M)
        if match:
            port = int(match[1])
            if not 1 <= port <= 65535:
                die(f"invalid ListenPort in {path}")
            v4.append(f"-A {input_chain} -i {wan} -p udp --dport {port} -j ACCEPT")

    # Outbound traffic must originate from the exact client networks on the IPIP receiver.
    for subnet in subnets:
        v4.append(f"-A {forward} -i {ipip} -o {wan} -s {subnet} -j {tx}")
    for name in (SERVER_ENV_IPSET_NAME + "_main", SERVER_ENV_IPSET_NAME):
        v4.append(f"-A {tx} -m set --match-set {name} dst -j DROP")
    for proto in ("tcp", "udp"):
        v4.append(f"-A {tx} -p {proto} -m ndpi --proto bittorrent -j DROP")

    # Check the egress interface and client subnet separately instead of their cross product.
    for iface in [ipip, *ifaces]:
        v4.append(
            f"-A {forward} -i {wan} -o {iface} "
            f"-m conntrack --ctstate ESTABLISHED,RELATED -j {rx}"
        )
    for subnet in subnets:
        v4.append(f"-A {rx} -d {subnet} -j {rx_lan}")
    for proto in ("tcp", "udp"):
        v4.append(f"-A {rx_lan} -p {proto} -m ndpi --all")

    for chain, direction, key in ((tx, "tx", "src"), (rx_lan, "rx", "dst")):
        for network in ranges:
            a, b, *_ = network.split(".")
            v4.append(
                f"# accounting -A {chain} -m set --match-set mesh_{direction}_{a}_{b} {key}"
            )
        v4.append(f"-A {chain} -j ACCEPT")

    for subnet in subnets:
        target = f"SNAT --to-source {hub.exit_ip}" if hub.exit_ip else "MASQUERADE"
        nat.append(
            f"-A {nat_chain} -s {subnet} -o {wan} -m conntrack --ctdir ORIGINAL -j {target}"
        )

    v4.append(f"-A {forward} -i {ipip} -o {wan} -j DROP")
    for iface in ifaces:
        v4.extend(
            [
                f"-A {forward} -i {iface} -o {wan} -j DROP",
                f"-A {forward} -i {iface} -j {mesh_chain}",
                f"-A {mesh_chain} -o {iface} -j ACCEPT",
            ]
        )
    return {
        name: "\n".join([*rules, "COMMIT", ""])
        for name, rules in zip(SERVER_FIREWALL_FILES, (v4, v6, nat))
    }


def build_server_ipsets_env(cfg: ConfigData) -> str:
    values = {
        "COUNTRIES": " ".join(cfg.exit_direct.countries),
        "ASNS": " ".join(cfg.exit_direct.asns),
        "DIR": RUNTIME_IPSETS_DIR,
        "STATIC_NAME": RUNTIME_DIRECT_STATIC_NAME,
        "OUT_NAME": RUNTIME_DIRECT_OUT_NAME,
        "IPINFO_URL": URL_IPINFO_LITE_CSV_GZ,
        "IPVERSE_ASN_URL": URL_IPVERSE_ASN,
        "CIDR_OVER_COVERAGE": DIRECT_CIDR_OVER_COVERAGE,
        "CONNECT_TIMEOUT": str(UPDATE_IPSETS_CURL_CONNECT_TIMEOUT),
        "MAX_TIME": str(UPDATE_IPSETS_CURL_MAX_TIME),
        "RETRY": str(UPDATE_IPSETS_CURL_RETRY),
    }
    return "\n".join(
        [
            "# Runtime settings consumed by update-ipsets.sh and awg-server.sh.",
            *(f"{key}={shell_quote(str(value))}" for key, value in values.items()),
            "",
        ]
    )
