#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import json
import os
import re
from pathlib import Path

from .default import (
    CONFIG_KEY_MATERIALS_KEY_PATH,
    CONFIG_KEY_SECRETS_KEY_PATH,
    CONFIG_KEY_SSH_KEY_DIR,
    GENERATED_ROOT,
    OWMB_PLAIN_MATERIAL_MARKER,
    OWMB_PLAIN_SECRET_MARKER,
)
from .process import die


def unique_json_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


# Plaintext markers are only an explicit editing format for the secrets CLI.
# They are not a supported input format for generated configurations.
VALID_CONFIG_MARKERS = {"OWMB_ENC_SECRET_V1", "OWMB_ENC_MATERIAL_V1"}
# Recognize marker-shaped tokens generically. Only the current names below are
# permitted in config.json; every other marker is a normal input error.
MARKER_NAME_RE = re.compile(r"\b((?:OWMB_[A-Z0-9_]+|[A-Z][A-Z0-9_]*_V[0-9]+))\s*\{")


def validate_config_markers(
    value: object, where: str = "config", *, allow_plain_markers: bool = False
) -> None:
    valid_markers = VALID_CONFIG_MARKERS
    if allow_plain_markers:
        valid_markers = valid_markers | {
            OWMB_PLAIN_SECRET_MARKER,
            OWMB_PLAIN_MATERIAL_MARKER,
        }
    if isinstance(value, str):
        for match in MARKER_NAME_RE.finditer(value):
            marker = match.group(1)
            if marker not in valid_markers:
                die(f"{where}: unsupported secret/key marker: {marker}")
    elif isinstance(value, dict):
        for name, item in value.items():
            validate_config_markers(
                item, f"{where}.{name}", allow_plain_markers=allow_plain_markers
            )
    elif isinstance(value, list):
        for i, item in enumerate(value):
            validate_config_markers(
                item, f"{where}[{i}]", allow_plain_markers=allow_plain_markers
            )


def validate_external_key_paths(raw: dict[str, object], config_path: Path) -> None:
    roots = {
        config_path.parent.resolve(),
        Path(__file__).resolve().parents[1],
        GENERATED_ROOT.resolve(),
    }
    for field in (
        CONFIG_KEY_SSH_KEY_DIR,
        CONFIG_KEY_SECRETS_KEY_PATH,
        CONFIG_KEY_MATERIALS_KEY_PATH,
    ):
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            die(f"config.{field} must be a non-empty path")
        # Match the consumers: SSH uses cwd, master keys use config.json's parent.
        if field == CONFIG_KEY_SSH_KEY_DIR:
            base = Path.cwd()
        else:
            base = config_path.parent
            value = value.strip()
        path = Path(os.path.expandvars(os.path.expanduser(value)))
        path = base / path
        for candidate in (Path(os.path.abspath(path)), path.resolve()):
            if any(candidate.is_relative_to(root) for root in roots):
                die(f"config.{field} must be outside the repository: {path}")


def load_json_config(
    path: Path, *, allow_plain_markers: bool = False
) -> dict[str, object]:
    if not path.exists():
        die(f"missing config file: {path}")
    try:
        raw = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=unique_json_pairs,
        )
    except Exception as e:
        die(f"failed to parse JSON config {path}: {e}")
    if not isinstance(raw, dict):
        die("config must be a JSON object")
    validate_config_markers(raw, allow_plain_markers=allow_plain_markers)
    if raw.get("layout_version") == 2:
        validate_external_key_paths(raw, path)
    return raw
