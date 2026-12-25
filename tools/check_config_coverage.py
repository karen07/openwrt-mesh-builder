#!/usr/bin/env python3
"""Validate config.json and report schema and representative scenario coverage."""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tools.config_builder import build_config_data
from tools.config_io import load_json_config
from tools.config_schema import (
    ACCESS_POLICIES,
    ACCESS_PROTOCOLS,
    CONFIG_FIELD_CHOICES,
    CONFIG_FIELD_CONDITIONS,
    CONFIG_OBJECT_KEYS,
)


def select(value, path):
    """Follow a schema path, expanding array items and dynamic map values."""
    if not path:
        yield value
        return
    segment, *rest = path
    if not isinstance(value, dict):
        raise ValueError("expected an object")
    suffix = segment[-2:]
    key = segment[:-2] if suffix in ("[]", "{}") else segment
    if key not in value or value[key] is None:
        return
    child = value[key]
    if suffix == "[]":
        if not isinstance(child, list):
            raise ValueError("expected an array")
        children = child
    elif suffix == "{}":
        if not isinstance(child, dict):
            raise ValueError("expected a map")
        children = child.values()
    else:
        children = (child,)
    for item in children:
        yield from select(item, rest)


def values_at(configs, path):
    segments = path.split(".") if path else []
    try:
        return [item for cfg in configs for item in select(cfg, segments)]
    except ValueError as exc:
        raise ValueError(f"config{'.' + path if path else ''}: {exc}") from exc


def scenario_choices(configs):
    """Independent examples of important shapes and cross-field combinations."""
    routers = values_at(configs, "routers[]")
    groups = values_at(configs, "routers[].access[]")
    hubs = values_at(configs, "exit_hubs[]")
    devices = values_at(configs, "routers[].exit_route.devices[]")
    access_policies = values_at(configs, "routers[].exit_route.access[]")
    pppoe = values_at(configs, "routers[].pppoe")
    dhcp = values_at(configs, "routers[].dhcp_hosts[]")
    awg = values_at(configs, "routers[].access[].awg")

    roles = set()
    for cfg in configs:
        mesh = {hub["name"] for hub in cfg.get("mesh_hubs", [])}
        for router in cfg["routers"]:
            if router["name"] in mesh:
                roles.add("mesh hub")
            elif "public_endpoint" in router:
                roles.add("public non-hub")
            else:
                roles.add("non-public leaf")
    yield "router roles", roles, {"mesh hub", "public non-hub", "non-public leaf"}
    yield "EXIT types", {
        (
            "SNAT"
            if (hub.get("exit_ip") or "").strip()
            else (
                "MASQUERADE" if (hub.get("listen_ip") or "").strip() else "reverse-only"
            )
        )
        for hub in hubs
    }, {"SNAT", "MASQUERADE", "reverse-only"}
    yield "Access protocol/policy", {
        (group["protocol"].lower(), group["policy"].lower()) for group in groups
    }, {
        (protocol, policy)
        for protocol in ACCESS_PROTOCOLS
        for policy in ACCESS_POLICIES
    }

    def presence(label, objects, field):
        return label, {obj.get(field) is not None for obj in objects}, {True, False}

    yield presence("router version override", routers, "openwrt_version")
    yield presence("router package override", routers, "packages")
    yield presence("router EXIT policy override", routers, "exit_route")
    yield presence("router PPPoE", routers, "pppoe")
    yield presence("PPPoE MTU override", pppoe, "mtu")
    yield presence(
        "device AUTO list override",
        [d for d in devices if d["mode"] == "AUTO"],
        "auto_exit",
    )
    yield presence("device disabled explicit", devices, "disabled")
    yield "router Access policy presence", {
        "present" if (router.get("exit_route") or {}).get("access") else "absent"
        for router in routers
    }, {"present", "absent"}
    yield presence(
        "Access AUTO list override",
        [policy for policy in access_policies if policy["mode"] == "AUTO"],
        "auto_exit",
    )
    for field in ("wifi_2g", "wifi_5g", "wifi_6g"):
        yield presence(field, routers, field)
    for field in ("random_trailers", "disable_cookies", "content_padding_addition"):
        yield presence(f"AWG {field} override", awg, field)
    yield "DHCP option types", {
        (
            "none"
            if "dhcp_options" not in host
            else (
                "DNS only"
                if all(option.startswith("6,") for option in host["dhcp_options"])
                else "other"
            )
        )
        for host in dhcp
    }, {"none", "DNS only", "other"}
    versions = values_at(configs, "openwrt_version") + values_at(
        configs, "routers[].openwrt_version"
    )
    yield "OpenWrt version types", {
        "snapshot" if version.strip().endswith("-SNAPSHOT") else "release"
        for version in versions
    }, {"release", "snapshot"}
    overrides = [
        entry for router in routers for entry in (router.get("packages") or [])
    ]
    yield "package override operations", {entry[0] for entry in overrides}, {"+", "-"}
    targets = [
        obj.get(field)
        for obj in routers + groups
        for field in ("allow_to_router", "allow_to_lan")
    ]
    yield "ACL target shapes", {
        "none" if not value else "string" if isinstance(value, str) else "list"
        for value in targets
    }, {"none", "string", "list"}
    yield "ACL target scope", {
        "all" if "all" in ([value] if isinstance(value, str) else value) else "named"
        for value in targets
        if value
    }, {"all", "named"}


def report(configs):
    missing = total = covered = 0

    def check(label, observed, expected):
        nonlocal missing, total, covered
        absent = expected - observed
        count = len(expected) - len(absent)
        total += len(expected)
        covered += count
        missing += len(absent)
        print(f"{'MISSING' if absent else 'OK':7} {label}: {count}/{len(expected)}")
        for item in sorted(absent, key=str):
            print(f"        {item}")

    for path, keys in CONFIG_OBJECT_KEYS.items():
        label = f"config.{path}" if path else "config"
        observed = set()
        objects = values_at(configs, path)
        for obj in objects:
            if not isinstance(obj, dict):
                raise ValueError(f"{label}: expected an object")
            unknown = obj.keys() - keys
            if unknown:
                raise ValueError(f"{label}: unknown keys: {', '.join(sorted(unknown))}")
            observed.update(key for key, value in obj.items() if value is not None)
        applicable = set(keys)
        for key, (selector, choices) in CONFIG_FIELD_CONDITIONS.get(path, {}).items():
            relevant = []
            for obj in objects:
                value = obj.get(selector)
                if isinstance(value, str) and value in choices:
                    relevant.append(obj)
                elif key in obj:
                    raise ValueError(f"{label}.{key}: not applicable to selected mode")
            if not relevant:
                applicable.discard(key)
                print(f"N/A     {label}.{key}: conditional field")
            elif any(obj.get(key) is None for obj in relevant):
                observed.discard(key)
        check(label, observed, applicable)

    for path, (choices, normalize) in CONFIG_FIELD_CHOICES.items():
        # JSON true/false must not match integers 1/0 in Python sets.
        observed = set()
        for value in values_at(configs, path):
            if type(value) not in {type(choice) for choice in choices}:
                raise ValueError(f"config.{path}: invalid choice type")
            if normalize:
                value = normalize(value)
            if value not in choices:
                raise ValueError(f"config.{path}: unsupported choice")
            observed.add(value)
        if "[]" not in path and "{}" not in path:
            # A single field needs one valid selected value, not every choice.
            check(
                f"config.{path} (singleton choice)",
                {"selected"} if observed else set(),
                {"selected"},
            )
        else:
            check(
                f"config.{path} (choices)",
                {json.dumps(value) for value in observed},
                {json.dumps(value) for value in choices},
            )

    print(f"\nSchema coverage: {covered}/{total}; missing: {missing}")
    schema_missing = missing
    missing = total = covered = 0
    for label, observed, expected in scenario_choices(configs):
        check(label, observed, expected)
    print(f"\nScenario coverage: {covered}/{total}; missing: {missing}")
    return 1 if schema_missing or missing else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    path = PROJECT_ROOT / "config.json"
    print(f"Input: {path}")
    try:
        cfg = load_json_config(path)
        build_config_data(cfg)
        return report([cfg])
    except SystemExit as exc:
        if exc.code == 1:
            return 2
        raise
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
