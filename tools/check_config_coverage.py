#!/usr/bin/env python3
"""Ensure the bundled demonstration config covers the current config schema.

No network, firmware builder or external credentials needed; checks declarative
coverage and the in-process schema/model/runtime serialization.
"""

import sys

sys.dont_write_bytecode = True

import argparse
import contextlib
import copy
import io
from pathlib import Path
from tempfile import TemporaryDirectory

# Make the project package importable when running this file directly.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tools import awg_model
from tools import config_schema as schema
from tools.awg_model import AWG_KEYS
from tools.clean_generated import BOOTSTRAP, custom_bootstrap
from tools.config_builder import build_config_data
from tools.config_io import load_json_config
from tools.country_domains import domains_for_countries
from tools.default import ROUTING_MODES
from tools.generate_dhcp import build_dhcp_text, router_allow_to_router_targets
from tools.generate_router_misc import (
    build_doh_source_addr_block,
    update_doh_source_addr_block,
)
from tools.generate_runtime import (
    build_exit_route_config,
    build_router_runtime_configs,
)
from tools.link_model import exit_exit_link_pairs
from tools.uci import parse_uci_block, split_uci_blocks


def check(title, actual, required, problems):
    missing = set(required) - set(actual)
    if missing:
        problems.append(
            f"{title}: missing {', '.join(map(str, sorted(missing, key=str)))}"
        )
    else:
        print(f"OK: {title}: {len(required)}/{len(required)}")


def union_keys(items):
    result = set()
    for item in items:
        result.update(item)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(PROJECT_ROOT / "config.json"))
    args = parser.parse_args()

    cfg_file = Path(args.config)
    raw = load_json_config(cfg_file)
    schema.validate_config_known_keys(raw)
    # Only during this in-memory coverage test, substitute a synthetic HMAC
    # master key. The real loader lazily creates a key file under ~/.ssh;
    # a checker must not mutate the user's private material or home directory.
    awg_model.master_key = lambda *_args, **_kwargs: bytes(32)
    cfg = build_config_data(raw)
    # Synthetic registry values exercise the dynamic path without any network.
    mapping = {
        country: [country, f"xn--fixture-{country}"]
        for country in cfg.exit_direct.countries
    }
    cfg = build_config_data(raw, country_domains=mapping)
    routers = raw["routers"]
    groups = [a for r in routers for a in r.get("access", [])]
    dhcp_hosts = [h for r in routers for h in r.get("dhcp_hosts", [])]
    route_rules = [
        rule for r in routers for rule in r.get("exit_route", {}).get("devices", [])
    ]
    route_policies = [r["exit_route"] for r in routers if "exit_route" in r]

    # Exercise new fields without changing the existing demo router behavior.
    names = sorted(cfg.exit_hubs_by_name)
    fixed_default = {"mode": "EXIT_FAIL_CLOSED", "exit": names[0]}
    extra_devices = [
        {"ip": "10.101.1.56", "mode": "AUTO", "auto_exit": names[:2]},
        {"ip": "10.101.1.57", "mode": "DEFAULT", "disabled": True},
        {"ip": "10.101.1.58", "mode": "DIRECT", "disabled": False},
    ]
    regions = {
        "top-level keys": (schema.CONFIG_KEYS, [raw]),
        "device profile keys": (
            schema.DEVICE_PROFILE_KEYS,
            list(raw["device_profiles"].values()),
        ),
        "router keys": (schema.ROUTER_KEYS, routers),
        "wifi keys": (
            schema.WIFI_KEYS,
            [r[k] for r in routers for k in schema.WIFI_CONFIG_KEYS if k in r],
        ),
        "pppoe keys": (
            schema.PPPOE_KEYS,
            [r["pppoe"] for r in routers if "pppoe" in r],
        ),
        "DHCP host keys": (schema.DHCP_HOST_KEYS, dhcp_hosts),
        "mesh hub keys": (schema.MESH_HUB_KEYS, raw["mesh_hubs"]),
        "EXIT hub keys": (schema.EXIT_HUB_KEYS, raw["exit_hubs"]),
        "access group keys": (schema.ACCESS_KEYS, groups),
        "AmneziaWG keys": (AWG_KEYS, [g["awg"] for g in groups if "awg" in g]),
        "device routing keys": (schema.DEVICE_ROUTE_KEYS, route_rules + extra_devices),
        "router EXIT route keys": (schema.EXIT_ROUTE_KEYS, route_policies),
        "default EXIT route keys": (
            schema.DEFAULT_EXIT_ROUTE_KEYS,
            [raw["exit_route"], fixed_default],
        ),
    }
    problems = []
    for title, (required, items) in regions.items():
        check(title, union_keys(items), required, problems)

    check(
        "device routing modes",
        [x["mode"] for x in route_rules + extra_devices],
        ROUTING_MODES | {"DEFAULT"},
        problems,
    )
    check(
        "router EXIT route modes",
        [x["mode"] for x in route_policies],
        ROUTING_MODES,
        problems,
    )
    check(
        "access protocols",
        [x["protocol"] for x in groups],
        schema.ACCESS_PROTOCOLS,
        problems,
    )
    check(
        "access policies",
        [x["policy"] for x in groups],
        schema.ACCESS_POLICIES,
        problems,
    )
    check(
        "protocol/policy pairs",
        [(x["protocol"], x["policy"]) for x in groups],
        [(p, q) for p in schema.ACCESS_PROTOCOLS for q in schema.ACCESS_POLICIES],
        problems,
    )
    check(
        "Wi-Fi bands",
        [k for r in routers for k in schema.WIFI_CONFIG_KEYS if k in r],
        schema.WIFI_CONFIG_KEYS,
        problems,
    )
    check(
        "hub access_only boolean",
        [h.get("access_only", False) for h in raw["mesh_hubs"]],
        (True, False),
        problems,
    )
    check(
        "EXIT endpoint types",
        [
            (
                "reverse"
                if "listen_ip" not in h
                else "snat" if "exit_ip" in h else "masquerade"
            )
            for h in raw["exit_hubs"]
        ],
        ("reverse", "masquerade", "snat"),
        problems,
    )
    check(
        "WAN types",
        ["pppoe" if "pppoe" in r else "dhcp" for r in routers],
        ("pppoe", "dhcp"),
        problems,
    )
    check(
        "PPPoE MTU variants",
        [
            "explicit" if "mtu" in r["pppoe"] else "default"
            for r in routers
            if "pppoe" in r
        ],
        ("explicit", "default"),
        problems,
    )
    check(
        "DHCP reservation kinds",
        [
            (
                "plain"
                if "dhcp_options" not in h
                else (
                    "dns_only"
                    if all(v.startswith("6,") for v in h["dhcp_options"])
                    else "other_options"
                )
            )
            for h in dhcp_hosts
        ],
        ("plain", "dns_only", "other_options"),
        problems,
    )
    check(
        "per-router package override kinds",
        [p[0] for r in routers for p in r.get("packages", [])],
        ("+", "-"),
        problems,
    )
    check(
        "version variants",
        [
            (
                "snapshot"
                if r.get("openwrt_version", raw["openwrt_version"]).endswith(
                    "-SNAPSHOT"
                )
                else "release"
            )
            for r in routers
        ],
        ("release", "snapshot"),
        problems,
    )
    check(
        "access AWG random_trailers booleans",
        [
            g["awg"].get("random_trailers")
            for g in groups
            if "awg" in g and "random_trailers" in g["awg"]
        ],
        (True, False),
        problems,
    )
    check(
        "access AWG disable_cookies booleans",
        [
            g["awg"].get("disable_cookies")
            for g in groups
            if "awg" in g and "disable_cookies" in g["awg"]
        ],
        (True, False),
        problems,
    )

    # Verify the new single-list UCI contract for every generated router.
    for router in routers:
        name = router["name"]
        text = build_exit_route_config(cfg, name)
        policy = cfg.exit_routes_by_router[name].policy
        if f"option mode '{policy.mode}'" not in text:
            problems.append(f"{name}: missing generated UCI mode {policy.mode}")
        order = router.get("exit_route", {}).get(
            "auto_exit", raw["exit_route"]["auto_exit"]
        )
        if list(policy.auto_exit) != order:
            problems.append(f"{name}: effective model AUTO order mismatch")
        dhcp = build_dhcp_text(cfg, name)
        local_ip = cfg.router_by_name[name].lan_ipaddr.split("/", 1)[0]
        if dhcp.count("option name 'mesh.ru'") != 1 or (
            f"option name 'mesh.ru'\n    option ip '{local_ip}'" not in dhcp
        ):
            problems.append(f"{name}: missing or incorrect local DNS record")
        records = [
            block["options"]
            for block in map(parse_uci_block, split_uci_blocks(dhcp))
            if block.get("type") == "hostrecord"
        ]
        expected = [{"name": "mesh.ru", "ip": local_ip}]
        for target in router_allow_to_router_targets(cfg, name):
            label = target.lower().replace("_", "-")
            ip = cfg.router_by_name[target].lan_ipaddr.split("/", 1)[0]
            expected.append({"name": f"{label}.mesh.ru", "ip": ip})
        if records != expected:
            problems.append(f"{name}: incorrect mesh DNS host records")
        node = cfg.router_by_name[name]
        old = (
            "    # Set DoH source address\n"
            f"    uci -q set https-dns-proxy.config.source_addr='{local_ip}'\n\n"
        )
        custom = "    echo custom\n"
        managed = build_doh_source_addr_block(node)
        updated = update_doh_source_addr_block(old + custom, node)
        if (
            updated != managed + custom
            or update_doh_source_addr_block(updated, node) != updated
            or "uci -q set dhcp.@dnsmasq[0].local='/mesh.ru/'" not in managed
            or "uci -q set dhcp.@dnsmasq[0].domain='lan.mesh.ru'" not in managed
        ):
            problems.append(f"{name}: DNS bootstrap migration or regeneration failed")
        for domain in ("internal", "mesh.ru"):
            previous_zone = (
                "    # Set DNS zone and DoH source address\n"
                f"    uci -q set https-dns-proxy.config.source_addr='{local_ip}'\n"
                f"    uci -q set dhcp.@dnsmasq[0].local='/{domain}/'\n"
                f"    uci -q set dhcp.@dnsmasq[0].domain='{domain}'\n\n"
            )
            if (
                update_doh_source_addr_block(previous_zone + custom, node)
                != managed + custom
            ):
                problems.append(f"{name}: previous DNS zone migration failed: {domain}")
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / BOOTSTRAP
            path.parent.mkdir(parents=True)
            path.write_text(
                "#!/bin/sh\n\ncustomization() {\n"
                + updated
                + "}\n\n# Unique part up to this line\n",
                encoding="utf-8",
            )
            preserved = {}
            custom_bootstrap(root, preserved)
            cleaned = preserved[BOOTSTRAP].data.decode("utf-8")
            if (
                "dnsmasq" in cleaned
                or "source_addr" in cleaned
                or custom not in cleaned
            ):
                problems.append(
                    f"{name}: DNS bootstrap clean did not preserve custom code"
                )
        actual = [
            line.split("'", 2)[1]
            for line in text.split("\nconfig exit", 1)[0].splitlines()
            if line.startswith("    list auto_exit '")
        ]
        if actual != list(order) or not actual:
            problems.append(f"{name}: generated auto_exit order mismatch")
        if "base_auto_exit" in text:
            problems.append(f"{name}: obsolete base_auto_exit present")
    if "config device" not in build_exit_route_config(cfg, "Spine01"):
        problems.append("Spine01: no serialized per-device route rules")

    # Both independent runtime configurations derive from one country policy.
    expected_domains = domains_for_countries(cfg.exit_direct.countries, mapping)
    if cfg.exit_direct.domains != expected_domains:
        problems.append("incorrect derived country DNS zones")
    for router in cfg.routers:
        runtime = build_router_runtime_configs(cfg, router.name)
        for config_name, key, expected in (
            ("update_ipsets", "country", cfg.exit_direct.countries),
            ("dns_failover", "provider_domain", expected_domains),
        ):
            actual = [
                line.split("'", 2)[1]
                for line in runtime[config_name].splitlines()
                if line.startswith(f"    list {key} '")
            ]
            if actual != expected:
                problems.append(f"{router.name}: incorrect {config_name}.{key}")
    if not problems:
        print("OK: shared country policy, independent IP and DNS runtime configs")

    # Exercise inherited defaults and reject ambiguous or invalid declarations.
    names = sorted(cfg.exit_hubs_by_name)
    inherited = copy.deepcopy(raw)
    inherited.pop("exit_route")
    fallback = build_config_data(inherited)
    if fallback.default_exit_route.auto_exit != tuple(names):
        problems.append("missing default EXIT order: expected sorted hub names")
    for router in inherited["routers"]:
        if "auto_exit" not in router.get("exit_route", {}):
            if fallback.exit_routes_by_router[router["name"]].policy.auto_exit != tuple(
                names
            ):
                problems.append(f"{router['name']}: missing inherited AUTO order")

    reordered = copy.deepcopy(raw)
    reordered["exit_route"]["auto_exit"] = list(reversed(names))
    changed = build_config_data(reordered)
    if changed.exit_hubs != cfg.exit_hubs:
        problems.append("reordering AUTO changed EXIT addressing")
    public = [name for name in reversed(names) if cfg.exit_hubs_by_name[name].listen_ip]
    if len(public) >= 3 and exit_exit_link_pairs(changed) != list(
        zip(public, public[1:] + public[:1])
    ):
        problems.append("public EXIT ring does not follow the common AUTO order")

    example = copy.deepcopy(raw)
    example["exit_route"].update(fixed_default)
    example["routers"][0]["exit_route"] = {"devices": extra_devices}
    model = build_config_data(example)
    route = model.exit_routes_by_router[example["routers"][0]["name"]]
    if route.policy != model.default_exit_route:
        problems.append("router does not inherit complete mesh policy")
    text = build_exit_route_config(model, example["routers"][0]["name"])
    for device in extra_devices:
        block = next(
            (
                b
                for b in text.split("\nconfig device\n")[1:]
                if f"option ip '{device['ip']}'" in b
            ),
            "",
        )
        if f"option mode '{device['mode']}'" not in block:
            problems.append(f"missing generated device mode: {device}")
        if (
            "disabled" in device
            and f"option disabled '{int(device['disabled'])}'" not in block
        ):
            problems.append(f"missing generated device disabled flag: {device}")
        for name in device.get("auto_exit", []):
            if f"list auto_exit '{name}'" not in block:
                problems.append(f"missing generated device AUTO entry: {device}")
    # Omitted device AUTO is not materialized: runtime inherits main.auto_exit.
    auto = next(
        d
        for d in cfg.exit_routes_by_router["Spine01"].devices
        if d.policy.mode == "AUTO"
    )
    if auto.policy.auto_exit:
        problems.append("device AUTO inheritance was flattened")
    for mode in ROUTING_MODES:
        candidate = copy.deepcopy(raw)
        candidate["exit_route"]["mode"] = mode
        if mode not in {"AUTO", "DIRECT"}:
            candidate["exit_route"]["exit"] = names[0]
        policy = build_config_data(candidate).exit_routes_by_router["Leaf02"].policy
        if policy.mode != mode:
            problems.append(f"missing inherited mesh mode {mode}")

    invalid = []
    for patch in (
        {"devices": []},
        {"mode": "DEFAULT"},
        {"mode": "direct"},
        {"mode": "EXIT_FAIL_CLOSED"},
        {"exit": names[0]},
    ):
        candidate = copy.deepcopy(raw)
        candidate["exit_route"].update(patch)
        invalid.append((f"invalid mesh policy {patch}", candidate))
    for patch in (
        {"ip": "10.101.1.50"},
        {"ip": "10.101.2.50"},
        {"ip": "10.101.1.59/32"},
        {"mode": "direct"},
        {"mode": "DEFAULT", "exit": names[0]},
        {"mode": "EXIT_FAIL_CLOSED"},
        {"auto_exit": []},
        {"auto_exit": ["UNKNOWN_EXIT"]},
        {"disabled": 1},
        {"disabled": None},
        {"src_ip": "10.101.1.59"},
    ):
        candidate = copy.deepcopy(raw)
        device = {"ip": "10.101.1.59", "mode": "DIRECT", **patch}
        candidate["routers"][0]["exit_route"]["devices"].append(device)
        invalid.append((f"invalid device {patch}", candidate))
    candidate = copy.deepcopy(raw)
    candidate["routers"][0]["routing_rules"] = []
    invalid.append(("obsolete routing_rules", candidate))
    for value in ([], None, [names[0], names[0]], ["UNKNOWN_EXIT"], [names]):
        for scope in ("default", "router"):
            candidate = copy.deepcopy(raw)
            if scope == "default":
                candidate["exit_route"]["auto_exit"] = value
            else:
                candidate["routers"][0]["exit_route"]["auto_exit"] = value
            invalid.append((f"{scope} auto_exit={value!r}", candidate))
    candidate = copy.deepcopy(raw)
    candidate["exit_route"]["auto_exit"] = names[:-1]
    invalid.append(("incomplete common AUTO order", candidate))
    for scope in ("default", "router"):
        candidate = copy.deepcopy(raw)
        target = candidate if scope == "default" else candidate["routers"][0]
        target["exit_order"] = names
        invalid.append((f"obsolete {scope} exit_order", candidate))
    for label, candidate in invalid:
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                build_config_data(candidate)
        except SystemExit as exc:
            if exc.code != 1:
                problems.append(f"{label}: unexpected exit code {exc.code}")
        else:
            problems.append(f"{label}: invalid configuration accepted")
    if not problems:
        print(
            "OK: mesh DNS, bootstrap migration/clean, AUTO inheritance, stable addressing and "
            f"{len(invalid)} invalid configurations"
        )

    if problems:
        raise SystemExit("FAILED:\n- " + "\n- ".join(problems))
    print(
        f"OK: valid config; {len(cfg.routers)} routers, {len(cfg.exit_hubs)} EXITs, "
        f"{len(groups)} access groups, {len(route_rules)} per-device policies"
    )


if __name__ == "__main__":
    main()
