#!/usr/bin/env python3
"""Display names for traffic client addresses, derived from config.json."""

import sys

sys.dont_write_bytecode = True

from .config_builder import build_config_data
from .default import ACCESS_SUBNET_CIDR


def name_rows(cfg):
    data = build_config_data(cfg)
    ips = {}
    subnets = {}
    for router in data.routers:
        subnets[router.subnet] = (router.name, "lan")
        ips[router.lan_ipaddr.split("/", 1)[0]] = (f"{router.name} (router)", "router")
    for groups in data.access.values():
        for group in groups:
            subnets[f"{group.subnet}.0/{ACCESS_SUBNET_CIDR}"] = (
                f"{group.router_name}: {group.name}",
                "access",
            )
            for user, ip in group.user_ips.items():
                ips[ip] = (user, "access")
    for dhcp in data.dhcp.values():
        for host in dhcp.hosts:
            ips[host.ip] = (host.name, "lan")
    return (
        sorted((ip, label, kind) for ip, (label, kind) in ips.items()),
        sorted((subnet, label, kind) for subnet, (label, kind) in subnets.items()),
    )


def refresh_names(db, cfg):
    ip_rows, subnet_rows = name_rows(cfg)
    current_ips = db.execute(
        "SELECT ip, label, kind FROM ip_names ORDER BY ip"
    ).fetchall()
    current_subnets = db.execute(
        "SELECT subnet, label, kind FROM subnet_names ORDER BY subnet"
    ).fetchall()
    with db:
        if current_ips != ip_rows:
            db.execute("DELETE FROM ip_names")
            db.executemany("INSERT INTO ip_names VALUES (?, ?, ?)", ip_rows)
        if current_subnets != subnet_rows:
            db.execute("DELETE FROM subnet_names")
            db.executemany("INSERT INTO subnet_names VALUES (?, ?, ?)", subnet_rows)
