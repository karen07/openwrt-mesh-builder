#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import json
from dataclasses import dataclass
from pathlib import Path

from .default import PACKAGE_REPO_INDEX_FILES
from .process import die, need, run_captured


@dataclass(frozen=True)
class ApkMeta:
    name: str
    version: str
    arch: str


def remove_package_indexes(package_dir: Path) -> None:
    for name in PACKAGE_REPO_INDEX_FILES:
        path = package_dir / name
        if path.exists():
            path.unlink()


def read_apk_metadata(path: Path) -> ApkMeta:
    """Read package identity from the APK v3 JSON metadata."""
    if not path.is_file():
        die(f"missing apk package: {path}")

    need("apk")
    result = run_captured(["apk", "adbdump", "--format", "json", str(path)])
    if result.returncode:
        detail = result.stderr.strip() or f"exit {result.returncode}"
        die(f"failed to read APK metadata for {path}: {detail}")

    try:
        info = json.loads(result.stdout)["info"]
        name, version, arch = (info[key] for key in ("name", "version", "arch"))
    except (ValueError, KeyError, TypeError):
        die(f"invalid APK v3 metadata for {path}")
    if not all(isinstance(value, str) and value for value in (name, version, arch)):
        die(f"invalid APK identity fields for {path}")
    return ApkMeta(name=name, version=version, arch=arch)


def apk_canonical_name(path: Path, expected_arch: str) -> str:
    meta = read_apk_metadata(path)
    if meta.arch not in {expected_arch, "noarch"}:
        die(f"{path}: bad APK arch: expected {expected_arch}, got {meta.arch}")
    return f"{meta.name}-{meta.version}.apk"
