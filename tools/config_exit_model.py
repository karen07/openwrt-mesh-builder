#!/usr/bin/env python3
import ipaddress
import re

from .config_model import (
    AccessGroup,
    ConfigData,
    DeviceExitRoute,
    ExitDirectConfig,
    ExitHub,
    ExitPolicy,
    RouterDef,
    RouterExitRoute,
)
from .config_schema import (
    DEVICE_ROUTING_MODES,
    EXIT_MODES_WITHOUT_EXIT,
    validate_auto_exit_shape,
)
from .country_domains import domains_for_countries
from .default import (
    ACCESS_SUBNET_CIDR,
    CONFIG_KEY_EXIT,
    CONFIG_KEY_MODE,
    EXIT_DIRECT_ASNS,
    EXIT_DIRECT_COUNTRIES,
    EXIT_DIRECT_STATIC_IPSETS,
    EXIT_POLICY_BASE,
    ROUTING_MODES,
)
from .net_model import (
    exit_announce_network,
    generated_exit_announce_network,
    generated_exit_node_ip,
)
from .process import die


def router_exit_ipip_iface_name(hub_name: str) -> str:
    # exit_hubs.name is already validated as uppercase ASCII and max 8 bytes.
    # OpenWrt ipip proto creates a Linux device named f"ipip-ip{hub_name}",
    # which therefore always fits the 15-byte visible Linux interface limit.
    return f"ip{hub_name}"


def load_auto_exit(
    value: object,
    where: str,
    exit_hubs_by_name: dict[str, ExitHub],
    *,
    require_all: bool = False,
) -> tuple[str, ...]:
    validate_auto_exit_shape(value, where)
    assert isinstance(value, list)
    for name in value:
        if name not in exit_hubs_by_name:
            die(f"{where}: unknown exit hub name: {name}")
    if require_all:
        missing = sorted(set(exit_hubs_by_name) - set(value))
        if missing:
            die(f"{where} must list every exit hub; missing: {', '.join(missing)}")
    return tuple(value)


def assign_generated_exit_announces(hubs: list[ExitHub]) -> list[ExitHub]:
    # Addresses depend only on EXIT names, not AUTO preference.
    hubs_by_name = {hub.name: hub for hub in hubs}
    all_names = sorted(hubs_by_name)
    out: list[ExitHub] = []
    for hub in hubs:
        node_ip = hub.node_ip or generated_exit_node_ip(hub.name, all_names)
        out.append(
            ExitHub(
                name=hub.name,
                node_ip=node_ip,
                listen_ip=hub.listen_ip,
                exit_ip=hub.exit_ip,
                announce=str(generated_exit_announce_network(hub.name, all_names)),
                port_range=hub.port_range,
            )
        )
    return sorted(out, key=lambda h: h.name)


def load_exit_policy(
    raw: dict[str, object],
    where: str,
    exit_hubs_by_name: dict[str, ExitHub],
    *,
    parent: ExitPolicy | None = None,
    device: bool = False,
    require_all: bool = False,
) -> ExitPolicy:
    modes = DEVICE_ROUTING_MODES if device else ROUTING_MODES
    mode = raw.get(CONFIG_KEY_MODE, parent.mode if parent else None)
    if not isinstance(mode, str) or mode not in modes:
        die(f"{where}.mode must be one of: {', '.join(sorted(modes))}")

    exit_name = None
    if mode in EXIT_MODES_WITHOUT_EXIT:
        if CONFIG_KEY_EXIT in raw:
            die(f"{where}.exit is not allowed for mode {mode}")
    else:
        inherited_exit = parent.exit_name if parent and mode == parent.mode else None
        exit_name = raw.get(CONFIG_KEY_EXIT, inherited_exit)
        if not isinstance(exit_name, str) or exit_name not in exit_hubs_by_name:
            die(f"{where}.exit must name a configured EXIT for mode {mode}")

    # An omitted device list stays absent in UCI: LuCI changes to main.auto_exit
    # then take effect for that device without regenerating the configuration.
    auto_exit = parent.auto_exit if parent else ()
    if "auto_exit" in raw:
        auto_exit = load_auto_exit(
            raw["auto_exit"],
            f"{where}.auto_exit",
            exit_hubs_by_name,
            require_all=require_all,
        )
    return ExitPolicy(mode, exit_name, auto_exit)


def load_router_exit_route(
    value: dict[str, object],
    where: str,
    *,
    router: RouterDef,
    exit_hubs_by_name: dict[str, ExitHub],
    parent: ExitPolicy,
) -> RouterExitRoute:
    policy = load_exit_policy(value, where, exit_hubs_by_name, parent=parent)
    router_net = ipaddress.IPv4Network(router.subnet, strict=True)
    devices = []
    seen_ips: set[str] = set()
    for idx, raw in enumerate(value.get("devices", []), start=1):
        device_where = f"{where}.devices[{idx}]"
        ip_value = raw.get("ip")
        try:
            if not isinstance(ip_value, str):
                raise ValueError("expected a string")
            address = ipaddress.IPv4Address(ip_value)
        except ValueError as exc:
            die(f"{device_where}.ip must be an IPv4 address without a mask: {exc}")
        ip = str(address)
        if address not in router_net:
            die(f"{device_where}.ip {ip} is outside router subnet {router_net}")
        if ip in seen_ips:
            die(f"{where}.devices: duplicate ip: {ip}")
        seen_ips.add(ip)
        disabled = raw.get("disabled")
        if "disabled" in raw and not isinstance(disabled, bool):
            die(f"{device_where}.disabled must be a boolean")
        device_policy = load_exit_policy(
            raw, device_where, exit_hubs_by_name, device=True
        )
        devices.append(DeviceExitRoute(ip, device_policy, disabled))

    access_routes = []
    seen_access_ips: set[str] = set()
    raw_access_routes = value.get("access", [])
    if not isinstance(raw_access_routes, list):
        die(f"{where}.access must be a list")
    for idx, raw in enumerate(raw_access_routes, start=1):
        access_where = f"{where}.access[{idx}]"
        ip_value = raw.get("ip")
        if not isinstance(ip_value, str):
            die(f"{access_where}.ip must be an IPv4 address without a mask")
        try:
            address = ipaddress.IPv4Address(ip_value)
        except ValueError as exc:
            die(f"{access_where}.ip must be an IPv4 address without a mask: {exc}")
        ip = str(address)
        if ip in seen_access_ips:
            die(f"{where}.access: duplicate ip: {ip}")
        seen_access_ips.add(ip)
        access_policy = load_exit_policy(
            raw, access_where, exit_hubs_by_name, device=True
        )
        access_routes.append(DeviceExitRoute(ip, access_policy))
    return RouterExitRoute(policy, tuple(devices), tuple(access_routes))


def validate_access_exit_routes(
    router_name: str,
    route: RouterExitRoute,
    groups: list[AccessGroup],
) -> None:
    where = f"routers[{router_name}]"
    seen_ips: dict[str, str] = {}
    for device in route.devices:
        seen_ips[device.ip] = "exit_route.devices"

    access_by_ip: dict[str, tuple[AccessGroup, str]] = {}
    for group in groups:
        for user_name, ip in group.user_ips.items():
            previous = access_by_ip.get(ip)
            if previous is not None:
                die(
                    f"{where}: duplicate Access IPv4 {ip}: "
                    f"{previous[0].name}/{previous[1]} and {group.name}/{user_name}"
                )
            access_by_ip[ip] = (group, user_name)

    for access_route in route.access:
        if access_route.ip not in access_by_ip:
            die(
                f"{where}.exit_route.access: IP {access_route.ip} does not "
                "belong to a configured Access user with a fixed IPv4"
            )
        previous = seen_ips.get(access_route.ip)
        if previous is not None:
            die(
                f"{where}: duplicate client IPv4 {access_route.ip}: "
                f"{previous} and exit_route.access"
            )
        seen_ips[access_route.ip] = "exit_route.access"


def routing_exit_policy_ids(cfg: ConfigData) -> dict[str, int]:
    # Stable globally: adding or removing client rules must not renumber tables.
    return {
        hub.name: EXIT_POLICY_BASE + idx + 1 for idx, hub in enumerate(cfg.exit_hubs)
    }


def router_required_exit_hubs(cfg: ConfigData, router_name: str) -> list[ExitHub]:
    # Every router must have an IPIP interface and a policy table for every exit.
    # A router-specific auto_exit only controls AUTO preference, not which exits
    # are available to manual/global or per-device routing rules in LuCI.
    if router_name not in cfg.router_by_name:
        die(f"unknown router for exit route targets: {router_name}")
    return list(cfg.exit_hubs)


def validate_exit_announce_set(hubs: list[ExitHub]) -> None:
    networks = [exit_announce_network(hub) for hub in hubs]
    if not networks:
        return

    prefixlen = networks[0].prefixlen
    for hub, network in zip(hubs, networks):
        if network.prefixlen != prefixlen:
            die(
                f"generated announce for exit_hubs[{hub.name}] uses /{network.prefixlen}; "
                f"all generated announce prefixes must use the same prefix length /{prefixlen}"
            )

    unique = sorted(set(networks), key=lambda n: int(n.network_address))
    for i, left in enumerate(unique):
        for right in unique[i + 1 :]:
            if left.overlaps(right):
                die(
                    f"generated exit announce prefixes must not overlap: {left} overlaps {right}"
                )


def unique_preserve_order(items: list[str], where: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    for item in items:
        if item in seen:
            die(f"{where}: duplicate entry: {item}")
        seen.add(item)
        out.append(item)

    return out


def normalize_exit_direct_subnet(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        die(f"{where} must be a non-empty IPv4 CIDR")
    raw = value.strip()

    try:
        network = ipaddress.IPv4Network(raw, strict=False)
    except ValueError as e:
        die(f"{where} must be an IPv4 CIDR: {e}")

    return str(network)


def normalize_exit_direct_country(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        die(f"{where} must be a two-letter country code")
    country = value.strip().lower()
    if not re.fullmatch(r"[a-z]{2}", country):
        die(f"{where} must be a two-letter country code: {value}")
    return country


def normalize_exit_direct_asn(value: object, where: str) -> str:
    if isinstance(value, int):
        asn = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
        asn = int(value.strip())
    else:
        die(f"{where} must be an integer ASN")

    if asn <= 0 or asn > 4294967295:
        die(f"{where} must be in 1..4294967295")

    return str(asn)


def load_exit_direct_config(
    country_domains: dict[str, list[str]] | None = None,
) -> ExitDirectConfig:
    subnets = unique_preserve_order(
        [
            normalize_exit_direct_subnet(
                item,
                f"default.EXIT_DIRECT_STATIC_IPSETS[{idx}]",
            )
            for idx, item in enumerate(EXIT_DIRECT_STATIC_IPSETS, start=1)
        ],
        "default.EXIT_DIRECT_STATIC_IPSETS",
    )
    countries = unique_preserve_order(
        [
            normalize_exit_direct_country(
                item,
                f"default.EXIT_DIRECT_COUNTRIES[{idx}]",
            )
            for idx, item in enumerate(EXIT_DIRECT_COUNTRIES, start=1)
        ],
        "default.EXIT_DIRECT_COUNTRIES",
    )
    asns = unique_preserve_order(
        [
            normalize_exit_direct_asn(
                item,
                f"default.EXIT_DIRECT_ASNS[{idx}]",
            )
            for idx, item in enumerate(EXIT_DIRECT_ASNS, start=1)
        ],
        "default.EXIT_DIRECT_ASNS",
    )

    return ExitDirectConfig(
        subnets=subnets,
        countries=countries,
        asns=asns,
        domains=domains_for_countries(countries, country_domains),
    )


def router_or_die(cfg: ConfigData, name: str) -> RouterDef:
    try:
        return cfg.router_by_name[name]
    except KeyError:
        die(f"unknown router: {name}")


def lan_subnet_prefix(cfg: ConfigData, router_name: str) -> str:
    return router_or_die(cfg, router_name).lan_prefix


def server_client_networks(cfg: ConfigData) -> list[ipaddress.IPv4Network]:
    networks = [ipaddress.IPv4Network(router.subnet) for router in cfg.routers]
    networks.extend(
        ipaddress.IPv4Network(f"{group.subnet}.0/{ACCESS_SUBNET_CIDR}")
        for groups in cfg.access.values()
        for group in groups
    )
    return networks


def server_exit_subnets(cfg: ConfigData) -> str:
    # Do not claim unused RFC1918 space on a shared VPS.
    return " ".join(
        str(net) for net in ipaddress.collapse_addresses(server_client_networks(cfg))
    )
