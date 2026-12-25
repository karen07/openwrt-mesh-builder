#!/usr/bin/env python3
import re

from .awg_model import AWG_KEYS
from .default import (
    ACCESS_POLICY_TRANSIT,
    ACCESS_POLICY_TRUSTED,
    CONFIG_KEY_ACCESS,
    CONFIG_KEY_ALLOW_TO_LAN,
    CONFIG_KEY_ALLOW_TO_ROUTER,
    CONFIG_KEY_ARCH,
    CONFIG_KEY_AWG,
    CONFIG_KEY_BOARD,
    CONFIG_KEY_DEVICE_PROFILE,
    CONFIG_KEY_DEVICE_PROFILES,
    CONFIG_KEY_DHCP_HOSTS,
    CONFIG_KEY_EXIT,
    CONFIG_KEY_EXIT_HUBS,
    CONFIG_KEY_EXIT_IP,
    CONFIG_KEY_EXIT_ROUTE,
    CONFIG_KEY_KEY,
    CONFIG_KEY_LISTEN_IP,
    CONFIG_KEY_MAIN_ROUTER,
    CONFIG_KEY_MATERIALS_KEY_PATH,
    CONFIG_KEY_MESH_HUBS,
    CONFIG_KEY_MODE,
    CONFIG_KEY_MTU,
    CONFIG_KEY_NAME,
    CONFIG_KEY_OPENWRT_VERSION,
    CONFIG_KEY_PACKAGES,
    CONFIG_KEY_PASSWORD,
    CONFIG_KEY_POLICY,
    CONFIG_KEY_PORT,
    CONFIG_KEY_PPPOE,
    CONFIG_KEY_PROTOCOL,
    CONFIG_KEY_ROUTERS,
    CONFIG_KEY_SECRETS_KEY_PATH,
    CONFIG_KEY_SSH_KEY_DIR,
    CONFIG_KEY_SSID,
    CONFIG_KEY_SUBNET,
    CONFIG_KEY_USERNAME,
    CONFIG_KEY_USERS,
    CONFIG_KEY_WIFI_2G,
    CONFIG_KEY_WIFI_5G,
    CONFIG_KEY_WIFI_6G,
    MIN_OPENWRT_VERSION,
    MIN_OPENWRT_VERSION_TEXT,
    PROTOCOL_AMNEZIAWG,
    PROTOCOL_OPENVPN,
    PROTOCOL_WIREGUARD,
    ROUTING_MODE_AUTO,
    ROUTING_MODE_DIRECT,
    ROUTING_MODES,
)
from .identifiers import (
    require_device_profile_arch,
    require_device_profile_board,
    require_file_identifier,
)
from .package_model import validate_config_package_list
from .process import die

CONFIG_KEYS = {
    "layout_version",
    CONFIG_KEY_SSH_KEY_DIR,
    CONFIG_KEY_SECRETS_KEY_PATH,
    CONFIG_KEY_MATERIALS_KEY_PATH,
    CONFIG_KEY_OPENWRT_VERSION,
    CONFIG_KEY_PACKAGES,
    CONFIG_KEY_DEVICE_PROFILES,
    CONFIG_KEY_MAIN_ROUTER,
    CONFIG_KEY_ROUTERS,
    CONFIG_KEY_MESH_HUBS,
    CONFIG_KEY_EXIT_HUBS,
    CONFIG_KEY_EXIT_ROUTE,
}

DEVICE_PROFILE_KEYS = {CONFIG_KEY_BOARD, CONFIG_KEY_ARCH}

ROUTER_KEYS = {
    "public_endpoint",
    CONFIG_KEY_NAME,
    CONFIG_KEY_OPENWRT_VERSION,
    CONFIG_KEY_DEVICE_PROFILE,
    CONFIG_KEY_SUBNET,
    CONFIG_KEY_PACKAGES,
    CONFIG_KEY_EXIT_ROUTE,
    CONFIG_KEY_ALLOW_TO_LAN,
    CONFIG_KEY_ALLOW_TO_ROUTER,
    CONFIG_KEY_WIFI_2G,
    CONFIG_KEY_WIFI_5G,
    CONFIG_KEY_WIFI_6G,
    CONFIG_KEY_PPPOE,
    CONFIG_KEY_DHCP_HOSTS,
    CONFIG_KEY_ACCESS,
}

WIFI_KEYS = {CONFIG_KEY_SSID, CONFIG_KEY_KEY}
PPPOE_KEYS = {CONFIG_KEY_USERNAME, CONFIG_KEY_PASSWORD, CONFIG_KEY_MTU}
DHCP_HOST_KEYS = {"name", "ip", "mac", "dhcp_options"}
WIFI_CONFIG_KEYS = (CONFIG_KEY_WIFI_2G, CONFIG_KEY_WIFI_5G, CONFIG_KEY_WIFI_6G)

MESH_HUB_KEYS = {CONFIG_KEY_NAME}

EXIT_HUB_KEYS = {
    CONFIG_KEY_NAME,
    CONFIG_KEY_LISTEN_IP,
    CONFIG_KEY_EXIT_IP,
}

ACCESS_PROTOCOLS = {PROTOCOL_WIREGUARD, PROTOCOL_OPENVPN, PROTOCOL_AMNEZIAWG}
ACCESS_POLICIES = {ACCESS_POLICY_TRUSTED, ACCESS_POLICY_TRANSIT}

FIREWALL_ALLOW_KIND_ROUTER = "router"
FIREWALL_ALLOW_KIND_LAN = "lan"

DEFAULT_EXIT_ROUTE_KEYS = {CONFIG_KEY_MODE, CONFIG_KEY_EXIT, "auto_exit"}
EXIT_ROUTE_KEYS = DEFAULT_EXIT_ROUTE_KEYS | {"devices", "access"}
DEVICE_ROUTE_KEYS = DEFAULT_EXIT_ROUTE_KEYS | {"ip", "disabled"}
ACCESS_ROUTE_KEYS = DEFAULT_EXIT_ROUTE_KEYS | {"ip"}

ACCESS_KEYS = {
    CONFIG_KEY_NAME,
    CONFIG_KEY_PROTOCOL,
    CONFIG_KEY_POLICY,
    CONFIG_KEY_PORT,
    CONFIG_KEY_SUBNET,
    CONFIG_KEY_USERS,
    CONFIG_KEY_ALLOW_TO_LAN,
    CONFIG_KEY_ALLOW_TO_ROUTER,
    CONFIG_KEY_AWG,
}


DEVICE_ROUTING_MODES = ROUTING_MODES | {"DEFAULT"}
EXIT_MODES_WITHOUT_EXIT = {ROUTING_MODE_AUTO, ROUTING_MODE_DIRECT, "DEFAULT"}

# JSON object locations for coverage. [] selects array items; {} selects
# values of a map with user-defined keys. Reuse the actual validator key sets.
CONFIG_OBJECT_KEYS = {
    "": CONFIG_KEYS,
    "device_profiles{}": DEVICE_PROFILE_KEYS,
    "routers[]": ROUTER_KEYS,
    **{f"routers[].{key}": WIFI_KEYS for key in WIFI_CONFIG_KEYS},
    "routers[].pppoe": PPPOE_KEYS,
    "routers[].dhcp_hosts[]": DHCP_HOST_KEYS,
    "routers[].access[]": ACCESS_KEYS,
    "routers[].access[].awg": AWG_KEYS,
    "routers[].access[].users[]": {"name", "ip", "cn"},
    "mesh_hubs[]": MESH_HUB_KEYS,
    "exit_hubs[]": EXIT_HUB_KEYS,
    "exit_route": DEFAULT_EXIT_ROUTE_KEYS,
    "routers[].exit_route": EXIT_ROUTE_KEYS,
    "routers[].exit_route.devices[]": DEVICE_ROUTE_KEYS,
    "routers[].exit_route.access[]": ACCESS_ROUTE_KEYS,
}

# A singleton cannot demonstrate mutually exclusive values in one config.
# Conditional fields are applicable only if at least one supplied object needs them.
CONFIG_FIELD_CONDITIONS = {
    "exit_route": {"exit": ("mode", ROUTING_MODES - EXIT_MODES_WITHOUT_EXIT)},
}

# Finite choices, not arbitrary strings/numbers or combinations of fields.
# Protocol and policy are case-insensitive in the actual config loaders.
CONFIG_FIELD_CHOICES = {
    "exit_route.mode": (ROUTING_MODES, None),
    "routers[].exit_route.mode": (ROUTING_MODES, None),
    "routers[].exit_route.devices[].mode": (DEVICE_ROUTING_MODES, None),
    "routers[].exit_route.access[].mode": (DEVICE_ROUTING_MODES, None),
    "routers[].access[].protocol": (ACCESS_PROTOCOLS, str.lower),
    "routers[].access[].policy": (ACCESS_POLICIES, str.lower),
    "routers[].exit_route.devices[].disabled": ({True, False}, None),
    "routers[].access[].awg.random_trailers": ({True, False}, None),
    "routers[].access[].awg.disable_cookies": ({True, False}, None),
}


def validate_default_exit_direct_config() -> None:
    from .config_exit_model import load_exit_direct_config

    load_exit_direct_config()


def require_known_keys(raw: dict[str, object], where: str, allowed: set[str]) -> None:
    unknown = sorted(set(raw) - allowed)
    if unknown:
        die(f"{where}: unknown config key(s): {', '.join(unknown)}")


def normalize_openwrt_version(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        die(f"{where} must be a non-empty string")

    version = value.strip()
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)*)(?:-SNAPSHOT)?", version)
    if match is None:
        die(
            f"{where} must be a release version or -SNAPSHOT version "
            f"and >= {MIN_OPENWRT_VERSION_TEXT}: {version}"
        )

    parts = match.group(1).split(".")
    major = int(parts[0])
    minor = int(parts[1]) if len(parts) > 1 else 0
    if (major, minor) < MIN_OPENWRT_VERSION:
        die(f"{where} must be >= {MIN_OPENWRT_VERSION_TEXT}")

    return version


def validate_auto_exit_shape(value: object, where: str) -> None:
    if not isinstance(value, list) or not value:
        die(f"{where} must be a non-empty list of exit hub names")

    seen: set[str] = set()
    for idx, name in enumerate(value, start=1):
        if not isinstance(name, str) or not name:
            die(f"{where}[{idx}] must be a non-empty exit hub name")
        if name in seen:
            die(f"{where}: duplicate exit hub name: {name}")
        seen.add(name)


def validate_config_known_keys(raw_cfg: dict[str, object]) -> None:
    require_known_keys(raw_cfg, "config", CONFIG_KEYS)
    if type(raw_cfg.get("layout_version")) is not int or raw_cfg["layout_version"] != 2:
        die("config.layout_version must be 2; migrate v1 explicitly")

    if CONFIG_KEY_EXIT_ROUTE in raw_cfg:
        default_route = raw_cfg[CONFIG_KEY_EXIT_ROUTE]
        if not isinstance(default_route, dict):
            die("config.exit_route must be an object")
        require_known_keys(default_route, "config.exit_route", DEFAULT_EXIT_ROUTE_KEYS)
        if "auto_exit" in default_route:
            validate_auto_exit_shape(
                default_route["auto_exit"], "config.exit_route.auto_exit"
            )

    raw_ssh_key_dir = raw_cfg.get(CONFIG_KEY_SSH_KEY_DIR)
    if raw_ssh_key_dir is None:
        die(
            f"missing required config key {CONFIG_KEY_SSH_KEY_DIR!r}; "
            "set it explicitly, for example: "
            '"ssh_key_dir": "~/.ssh/openwrt-mesh-builder"'
        )
    if not isinstance(raw_ssh_key_dir, str) or not raw_ssh_key_dir.strip():
        die(f"config.{CONFIG_KEY_SSH_KEY_DIR} must be a non-empty string")

    for key_name in (CONFIG_KEY_SECRETS_KEY_PATH, CONFIG_KEY_MATERIALS_KEY_PATH):
        raw_key_path = raw_cfg.get(key_name)
        if raw_key_path is None:
            die(f"missing required config key {key_name!r}")
        if not isinstance(raw_key_path, str) or not raw_key_path.strip():
            die(f"config.{key_name} must be a non-empty string")

    normalize_openwrt_version(
        raw_cfg.get(CONFIG_KEY_OPENWRT_VERSION),
        "config.openwrt_version",
    )

    raw_packages = raw_cfg.get(CONFIG_KEY_PACKAGES)
    if raw_packages is not None:
        validate_config_package_list(
            raw_packages,
            "config.packages",
            router_override=False,
        )

    raw_profiles = raw_cfg.get(CONFIG_KEY_DEVICE_PROFILES, {})
    if raw_profiles is not None:
        if not isinstance(raw_profiles, dict):
            die("config key 'device_profiles' must be an object")
        for profile_name, profile in raw_profiles.items():
            require_file_identifier(
                profile_name,
                f"device_profiles[{profile_name}] profile name",
            )
            if not isinstance(profile, dict):
                die(f"device_profiles[{profile_name}] must be an object")
            where = f"device_profiles[{profile_name}]"
            require_known_keys(profile, where, DEVICE_PROFILE_KEYS)
            require_device_profile_board(
                profile.get(CONFIG_KEY_BOARD), f"{where}.board"
            )
            require_device_profile_arch(profile.get(CONFIG_KEY_ARCH), f"{where}.arch")

    raw_routers = raw_cfg.get(CONFIG_KEY_ROUTERS, [])
    if raw_routers is not None:
        if not isinstance(raw_routers, list):
            die("config key 'routers' must be a list")
        for idx, raw in enumerate(raw_routers, start=1):
            if not isinstance(raw, dict):
                die(f"routers[{idx}] must be an object")
            name = raw.get(CONFIG_KEY_NAME, idx)
            where = f"routers[{name}]"
            require_known_keys(raw, where, ROUTER_KEYS)

            groups = raw.get(CONFIG_KEY_ACCESS)
            if groups is not None:
                if not isinstance(groups, list):
                    die(f"{where}.access must be a list")
                for group_idx, group in enumerate(groups, start=1):
                    if not isinstance(group, dict):
                        die(f"{where}.access[{group_idx}] must be an object")
                    group_name = group.get(CONFIG_KEY_NAME, group_idx)
                    group_where = f"{where}.access[{group_name}]"
                    require_known_keys(group, group_where, ACCESS_KEYS)
                    awg = group.get(CONFIG_KEY_AWG)
                    if awg is not None:
                        if not isinstance(awg, dict):
                            die(f"{group_where}.awg must be an object")
                        require_known_keys(awg, f"{group_where}.awg", AWG_KEYS)

            dhcp_hosts = raw.get(CONFIG_KEY_DHCP_HOSTS)
            if dhcp_hosts is not None:
                if not isinstance(dhcp_hosts, list):
                    die(f"{where}.dhcp_hosts must be a list")
                for host_idx, host in enumerate(dhcp_hosts, start=1):
                    host_where = f"{where}.dhcp_hosts[{host_idx}]"
                    if not isinstance(host, dict):
                        die(f"{host_where} must be an object")
                    require_known_keys(host, host_where, DHCP_HOST_KEYS)

            exit_route = raw.get(CONFIG_KEY_EXIT_ROUTE)
            if CONFIG_KEY_EXIT_ROUTE in raw:
                if not isinstance(exit_route, dict):
                    die(f"{where}.exit_route must be an object")
                require_known_keys(exit_route, f"{where}.exit_route", EXIT_ROUTE_KEYS)
                if "auto_exit" in exit_route:
                    validate_auto_exit_shape(
                        exit_route["auto_exit"], f"{where}.exit_route.auto_exit"
                    )

                if "devices" in exit_route:
                    devices = exit_route["devices"]
                    if not isinstance(devices, list):
                        die(f"{where}.exit_route.devices must be a list")
                    for idx, device in enumerate(devices, start=1):
                        device_where = f"{where}.exit_route.devices[{idx}]"
                        if not isinstance(device, dict):
                            die(f"{device_where} must be an object")
                        require_known_keys(device, device_where, DEVICE_ROUTE_KEYS)

                if "access" in exit_route:
                    access_routes = exit_route["access"]
                    if not isinstance(access_routes, list):
                        die(f"{where}.exit_route.access must be a list")
                    for idx, access_route in enumerate(access_routes, start=1):
                        access_where = f"{where}.exit_route.access[{idx}]"
                        if not isinstance(access_route, dict):
                            die(f"{access_where} must be an object")
                        require_known_keys(
                            access_route, access_where, ACCESS_ROUTE_KEYS
                        )

            packages = raw.get(CONFIG_KEY_PACKAGES)
            if packages is not None:
                validate_config_package_list(
                    packages,
                    f"{where}.packages",
                    router_override=True,
                )

            router_openwrt_version = raw.get(CONFIG_KEY_OPENWRT_VERSION)
            if router_openwrt_version is not None:
                normalize_openwrt_version(
                    router_openwrt_version,
                    f"{where}.openwrt_version",
                )

            profile_name = raw.get(CONFIG_KEY_DEVICE_PROFILE)
            if profile_name is None:
                die(f"{where}.device_profile is required")
            if not isinstance(profile_name, str) or not profile_name:
                die(f"{where}.device_profile must be a non-empty string")
            require_file_identifier(profile_name, f"{where}.device_profile")
            raw_profiles_for_check = raw_cfg.get(CONFIG_KEY_DEVICE_PROFILES, {})
            if (
                isinstance(raw_profiles_for_check, dict)
                and profile_name not in raw_profiles_for_check
            ):
                die(
                    f"{where}.device_profile references unknown profile: {profile_name}"
                )

            for wifi_key in WIFI_CONFIG_KEYS:
                wifi = raw.get(wifi_key)
                if wifi is not None:
                    if not isinstance(wifi, dict):
                        die(f"{where}.{wifi_key} must be an object")
                    require_known_keys(wifi, f"{where}.{wifi_key}", WIFI_KEYS)

            pppoe = raw.get(CONFIG_KEY_PPPOE)
            if pppoe is not None:
                if not isinstance(pppoe, dict):
                    die(f"{where}.{CONFIG_KEY_PPPOE} must be an object")
                require_known_keys(
                    pppoe,
                    f"{where}.{CONFIG_KEY_PPPOE}",
                    PPPOE_KEYS,
                )

    raw_mesh_hubs = raw_cfg.get(CONFIG_KEY_MESH_HUBS, [])
    if raw_mesh_hubs is not None:
        if not isinstance(raw_mesh_hubs, list):
            die("config key 'mesh_hubs' must be a list")
        for idx, raw in enumerate(raw_mesh_hubs, start=1):
            if not isinstance(raw, dict):
                die(f"mesh_hubs[{idx}] must be an object")
            name = raw.get(CONFIG_KEY_NAME, idx)
            where = f"mesh_hubs[{name}]"
            require_known_keys(raw, where, MESH_HUB_KEYS)
    raw_exit_hubs = raw_cfg.get(CONFIG_KEY_EXIT_HUBS, [])
    if raw_exit_hubs is not None:
        if not isinstance(raw_exit_hubs, list):
            die("config key 'exit_hubs' must be a list")
        for idx, raw in enumerate(raw_exit_hubs, start=1):
            if not isinstance(raw, dict):
                die(f"exit_hubs[{idx}] must be an object")
            name = raw.get(CONFIG_KEY_NAME, idx)
            where = f"exit_hubs[{name}]"
            require_known_keys(raw, where, EXIT_HUB_KEYS)

    validate_default_exit_direct_config()
