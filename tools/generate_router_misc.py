#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import re
import shutil

from .config_exit_model import router_or_die
from .config_model import ConfigData, RouterDef, WifiConfig
from .default import (
    CUSTOM_ROOT,
    DHCP_DNS_DOMAIN,
    MESH_DNS_DOMAIN,
    OWMB_ENC_SECRET_MARKER,
    OWMB_PLAIN_SECRET_MARKER,
    PROTOCOL_OPENVPN,
    SHELL_SECRET_WRAP_COL,
    WIFI_CELL_DENSITY,
    WIFI_COUNTRY,
    WIFI_ENCRYPTION_BY_KEY,
    WIFI_RADIO_BY_KEY,
)
from .file_ops import write
from .layout import router_path
from .net_model import ipv4_without_prefix

SECRET_MARKER_RE = re.compile(
    rf"^({re.escape(OWMB_ENC_SECRET_MARKER)}|"
    rf"{re.escape(OWMB_PLAIN_SECRET_MARKER)})\s*\{{\s*(.*?)\s*\}}$",
    re.S,
)


def build_subnet_hostname_block(router: RouterDef) -> str:
    return (
        "# Set subnet and name\n"
        f"uci -q set network.lan.ipaddr='{router.lan_ipaddr}'\n"
        f"uci -q set system.@system[0].hostname='{router.hostname}'\n"
    )


def build_doh_source_addr_block(router: RouterDef) -> str:
    source_addr = ipv4_without_prefix(router.lan_ipaddr)
    return (
        "# Set DNS zone and DoH source address\n"
        f"uci -q set https-dns-proxy.config.source_addr='{source_addr}'\n"
        f"uci -q set dhcp.@dnsmasq[0].local='/{MESH_DNS_DOMAIN}/'\n"
        f"uci -q set dhcp.@dnsmasq[0].domain='{DHCP_DNS_DOMAIN}'\n"
        "\n"
    )


def wrap_secret_marker_for_shell(value: str) -> str:
    # config.json is the source of truth for generated secret-bearing values.
    # Preserve the exact OWMB marker kind and base64/plain payload; only
    # normalize whitespace inside the marker and wrap long payloads so the
    # shell bootstrap remains readable.
    m = SECRET_MARKER_RE.fullmatch(value)
    if not m:
        return value

    marker = m.group(1)
    payload = re.sub(r"\s+", "", m.group(2))
    lines = [
        payload[i : i + SHELL_SECRET_WRAP_COL]
        for i in range(0, len(payload), SHELL_SECRET_WRAP_COL)
    ]
    return f"{marker}\n{{\n" + "\n".join(lines) + "\n}"


def shell_single_quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


def shell_config_value(value: str) -> str:
    return shell_single_quote(wrap_secret_marker_for_shell(value))


def shell_wifi_value(value: str) -> str:
    return shell_config_value(value)


def build_pppoe_block(cfg: ConfigData, router_name: str) -> str:
    pppoe = cfg.pppoe.get(router_name)
    if pppoe is None:
        return ""

    return (
        "# Replace existing WAN DHCP with PPPoE\n"
        "uci -q set network.wan.proto='pppoe'\n"
        f"uci -q set network.wan.mtu='{pppoe.mtu}'\n"
        "uci -q set network.wan.username="
        f"{shell_config_value(pppoe.username)}\n"
        "uci -q set network.wan.password="
        f"{shell_config_value(pppoe.password)}\n\n"
    )


def build_wifi_radio_block(
    wifi_by_key: dict[str, WifiConfig],
    wifi_key: str,
    radio: str,
    iface: str,
) -> list[str]:
    lines = [f"# Set Wi-Fi {radio}"]
    wifi = wifi_by_key.get(wifi_key)

    if wifi is None:
        lines.extend(
            [
                f"uci -q set wireless.{radio}.disabled='1'",
                f"uci -q set wireless.{iface}.disabled='1'",
            ]
        )
        return lines

    lines.extend(
        [
            f"uci -q delete wireless.{radio}.disabled",
            f"uci -q delete wireless.{iface}.disabled",
            f"uci -q set wireless.{radio}.country='{WIFI_COUNTRY}'",
            f"uci -q set wireless.{radio}.cell_density='{WIFI_CELL_DENSITY}'",
            f"uci -q set wireless.{iface}.ssid={shell_wifi_value(wifi.ssid)}",
            f"uci -q set wireless.{iface}.encryption='{WIFI_ENCRYPTION_BY_KEY[wifi_key]}'",
            f"uci -q set wireless.{iface}.key={shell_wifi_value(wifi.key)}",
        ]
    )
    return lines


def build_wifi_block(cfg: ConfigData, router_name: str) -> str:
    lines: list[str] = []
    wifi_by_key = cfg.wifi.get(router_name, {})

    for wifi_key, (radio, iface) in WIFI_RADIO_BY_KEY.items():
        if lines:
            lines.append("")
        lines.extend(build_wifi_radio_block(wifi_by_key, wifi_key, radio, iface))

    return "\n".join(lines).rstrip() + "\n\n"


def router_has_openvpn_access(cfg: ConfigData, router_name: str) -> bool:
    return any(g.protocol == PROTOCOL_OPENVPN for g in cfg.access.get(router_name, []))


OPENVPN_HOTPLUG = """#!/bin/sh
# shellcheck disable=SC2154

[ "$ACTION" = ifup ] || exit 0
[ -n "$INTERFACE" ] || exit 0

enabled="$(uci -q get "openvpn.$INTERFACE.enabled")"
[ "$enabled" = "1" ] || exit 0

logger -t babeld "Restarting babeld due to OpenVPN ifup of $INTERFACE ($DEVICE)"
/etc/init.d/babeld restart
"""


def update_bootstrap(cfg: ConfigData, router_name: str) -> None:
    router = router_or_die(cfg, router_name)
    body = (
        build_subnet_hostname_block(router)
        + "\n"
        + build_pppoe_block(cfg, router_name)
        + build_doh_source_addr_block(router)
        + build_wifi_block(cfg, router_name)
    )
    path = router_path(cfg, router_name, "bootstrap")
    write(path, "#!/bin/sh\n\n" + body + "uci commit\n\nexit 0\n")
    path.chmod(0o755)
    custom = CUSTOM_ROOT / router.slug / "custom.sh"
    if custom.is_file():
        target = path.with_name("99-owmb-custom")
        shutil.copyfile(custom, target)
        target.chmod(0o755)
    if router_has_openvpn_access(cfg, router_name):
        hotplug = router.path / "files/etc/hotplug.d/iface/99-babeld-openvpn"
        write(hotplug, OPENVPN_HOTPLUG)
        hotplug.chmod(0o755)
