#!/usr/bin/env python3
"""Report actual JSON field and finite-choice coverage against the config schema."""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tools.config_io import load_json_config
from tools.config_schema import (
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

    print(f"\nCoverage: {covered}/{total}; missing: {missing}")
    return 1 if missing else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        action="append",
        type=Path,
        help="JSON example (repeat to combine coverage; default: config.json)",
    )
    args = parser.parse_args()
    paths = args.config or [PROJECT_ROOT / "config.json"]
    for path in paths:
        print(f"Input: {path}")
    configs = [load_json_config(path) for path in paths]
    try:
        return report(configs)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
