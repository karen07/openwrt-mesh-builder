#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import argparse
import shutil
from pathlib import Path

from tools.change_report import (
    mute_intermediate_changes,
    report_file_changes,
    snapshot_files,
)
from tools.config_builder import build_config_data
from tools.config_io import load_json_config
from tools.config_model import ConfigData, DeviceProfile, RouterDef
from tools.country_domains import refresh_country_domains
from tools.default import (
    AWG_PACKAGE_NAMES,
    AWG_RELEASE_BASE_URL,
    CIDR_SQUASH_PACKAGE_NAMES,
    CIDR_SQUASH_RELEASE_BASE_URL,
    CONFIG_PATH,
    GENERATED_ROOT,
    LUCI_EXIT_ROUTE_PACKAGE_NAMES,
    LUCI_EXIT_ROUTE_RELEASE_BASE_URL,
    PACKAGE_CACHE_ROOT,
    PACKAGE_EXTENSION,
    PACKAGE_LOCAL_ROOT,
    PACKAGE_REPO_INDEX_FILES,
    PACKAGE_ROOT,
    ROUTER_PACKAGES_DIRNAME,
    ROUTERS_ROOT,
)
from tools.default import (
    ROUTER_EXAMPLE_DIR as EXAMPLE_ROUTER_DIR,
)
from tools.downloads import try_download_file
from tools.ensure_ssh_keys import main as ensure_ssh_keys_main
from tools.file_ops import copy_file_if_changed, remove_path
from tools.generate import main as generate_main
from tools.materials import validate_material_layout
from tools.packages import ApkMeta, read_apk_metadata, remove_package_indexes
from tools.process import die, need, run_checked, run_no_capture
from tools.validate import main as validate_main


def run(
    args: list[str],
    cwd: Path | None = None,
    quiet: bool = False,
) -> None:
    if quiet:
        run_checked(args, cwd=cwd, quiet=True)
    else:
        run_no_capture(args, cwd=cwd)


def ensure_example_router_dir() -> None:
    if not EXAMPLE_ROUTER_DIR.is_dir():
        die(f"missing example router directory: {EXAMPLE_ROUTER_DIR}")


def router_device_profile(cfg: ConfigData, router: RouterDef) -> DeviceProfile:
    return cfg.device_profiles[router.device_profile]


def profile_arch(profile: DeviceProfile) -> str:
    return profile.arch


def profile_board_arch(profile: DeviceProfile) -> tuple[str, str, str, str]:
    return profile.board, profile.arch, profile.target, profile.subtarget


def package_source_dir_from_profile(
    root: Path, version: str, profile: DeviceProfile
) -> Path:
    return root / version / profile.board / profile.arch


def validate_package_layout() -> None:
    for path in (PACKAGE_ROOT, PACKAGE_CACHE_ROOT, PACKAGE_LOCAL_ROOT):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            die(f"expected regular package directory: {path}")
    if PACKAGE_ROOT.exists():
        for path in sorted(PACKAGE_ROOT.iterdir()):
            if path not in (PACKAGE_CACHE_ROOT, PACKAGE_LOCAL_ROOT):
                die(
                    f"unclassified package path: {path}; move local APKs to packages/local first"
                )


def collect_packages(
    src_dir: Path, expected_arch: str
) -> dict[str, tuple[ApkMeta, Path]]:
    packages: dict[str, tuple[ApkMeta, Path]] = {}
    if not src_dir.exists():
        return packages
    if not src_dir.is_dir():
        die(f"expected package directory: {src_dir}")
    for src in sorted(src_dir.iterdir()):
        if src.name in PACKAGE_REPO_INDEX_FILES and src.is_file():
            continue
        if not src.is_file() or src.suffix != f".{PACKAGE_EXTENSION}":
            die(f"unexpected entry in APK source directory: {src}")
        meta = read_apk_metadata(src)
        if meta.arch not in {expected_arch, "noarch"}:
            die(f"{src}: bad APK arch: expected {expected_arch}, got {meta.arch}")
        if meta.name in packages:
            die(f"duplicate package name {meta.name} in {src_dir}")
        packages[meta.name] = (meta, src)
    return packages


def router_openwrt_version(cfg: ConfigData, router: RouterDef) -> str:
    return router.openwrt_version or cfg.openwrt_version


def require_release_package_identity(
    path: Path,
    package_name: str,
    expected_arch: str,
    where: str,
) -> None:
    meta = read_apk_metadata(path)
    if meta.name != package_name:
        die(f"{where}: package name {meta.name!r}, expected {package_name!r}")
    if meta.arch not in {expected_arch, "noarch"}:
        die(
            f"{where}: package arch {meta.arch!r}, expected "
            f"{expected_arch!r} or noarch"
        )


def ensure_named_release_packages_for_profile(
    version: str,
    profile: DeviceProfile,
    package_names: list[str],
    release_base_url: str,
    label: str,
) -> None:
    board, arch, target, subtarget = profile_board_arch(profile)

    local_dir = package_source_dir_from_profile(PACKAGE_LOCAL_ROOT, version, profile)
    local_packages = collect_packages(local_dir, arch)
    dst_dir = package_source_dir_from_profile(PACKAGE_CACHE_ROOT, version, profile)
    dst_dir.mkdir(parents=True, exist_ok=True)
    remove_package_indexes(dst_dir)

    postfix = f"_v{version}_{arch}_{target}_{subtarget}"
    base_url = f"{release_base_url}/v{version}"

    for package_name in package_names:
        if package_name in local_packages:
            continue
        simple_dst = dst_dir / f"{package_name}.{PACKAGE_EXTENSION}"

        if simple_dst.is_file() and simple_dst.stat().st_size > 0:
            require_release_package_identity(
                simple_dst,
                package_name,
                arch,
                f"{label} cached release {version} {board} {arch}",
            )
            continue

        release_file_name = f"{package_name}{postfix}.{PACKAGE_EXTENSION}"
        url = f"{base_url}/{release_file_name}"
        tmp_dst = dst_dir / release_file_name

        if not try_download_file(url, tmp_dst):
            die(
                f"failed to download {label} apk package "
                f"{package_name} for {version} {board} {arch}. Tried: {url}"
            )

        try:
            require_release_package_identity(
                tmp_dst,
                package_name,
                arch,
                f"{label} downloaded release {version} {board} {arch}",
            )
        except SystemExit:
            tmp_dst.unlink(missing_ok=True)
            raise
        tmp_dst.replace(simple_dst)
        print(f"Downloaded: {simple_dst}")


def ensure_release_packages(
    cfg: ConfigData,
    routers: list[RouterDef],
    package_names: list[str],
    release_base_url: str,
    label: str,
) -> None:
    seen: set[tuple[str, str, str]] = set()

    for router in routers:
        profile = router_device_profile(cfg, router)
        version = router_openwrt_version(cfg, router)

        board, arch, _target, _subtarget = profile_board_arch(profile)
        key = (version, board, arch)
        if key in seen:
            continue

        seen.add(key)
        ensure_named_release_packages_for_profile(
            version,
            profile,
            package_names,
            release_base_url,
            label,
        )


def sync_router_packages(
    cfg: ConfigData,
    router: RouterDef,
    version: str,
) -> None:
    profile = router_device_profile(cfg, router)
    cache_dir = package_source_dir_from_profile(PACKAGE_CACHE_ROOT, version, profile)
    local_dir = package_source_dir_from_profile(PACKAGE_LOCAL_ROOT, version, profile)
    dst_dir = router.path / ROUTER_PACKAGES_DIRNAME
    arch = profile_arch(profile)

    packages = collect_packages(cache_dir, arch)
    packages.update(collect_packages(local_dir, arch))
    if not packages:
        die(f"no apk packages found in {cache_dir} or {local_dir}")

    src_by_canonical_name = {}
    for meta, src in packages.values():
        canonical_name = f"{meta.name}-{meta.version}.{PACKAGE_EXTENSION}"
        if canonical_name in src_by_canonical_name:
            die(f"duplicate canonical package name: {canonical_name}")
        src_by_canonical_name[canonical_name] = src

    dst_dir.mkdir(parents=True, exist_ok=True)
    remove_package_indexes(dst_dir)
    for child in sorted(dst_dir.iterdir(), key=lambda p: p.name):
        if child.name not in src_by_canonical_name:
            remove_path(child)
    for canonical_name, src in sorted(src_by_canonical_name.items()):
        copy_file_if_changed(src, dst_dir / canonical_name)


def remove_all_package_caches() -> None:
    """Remove downloaded APKs and every generated router package directory."""
    validate_package_layout()
    targets = [PACKAGE_CACHE_ROOT]
    if ROUTERS_ROOT.is_symlink():
        die(f"refusing to clean symlinked router root: {ROUTERS_ROOT}")
    if ROUTERS_ROOT.exists():
        if not ROUTERS_ROOT.is_dir():
            die(f"expected router directory: {ROUTERS_ROOT}")
        for node in sorted(ROUTERS_ROOT.iterdir()):
            if node.is_symlink():
                die(f"refusing to clean packages under symlinked router: {node}")
            if node.is_dir():
                targets.append(node / ROUTER_PACKAGES_DIRNAME)

    # Validate all deletion targets before touching any package data.
    for target in targets:
        if target.is_symlink():
            die(f"refusing to clean symlinked package directory: {target}")
        if target.exists() and not target.is_dir():
            die(f"expected package directory: {target}")
    for target in targets:
        remove_path(target)


def refresh_all_packages(cfg: ConfigData, routers: list[RouterDef]) -> None:
    """Discard all cached APKs, then download and distribute fresh releases."""
    need("curl", "apk")
    remove_all_package_caches()
    for names, release_url, label in (
        (AWG_PACKAGE_NAMES, AWG_RELEASE_BASE_URL, "AWG2"),
        (CIDR_SQUASH_PACKAGE_NAMES, CIDR_SQUASH_RELEASE_BASE_URL, "CIDR-squash"),
        (
            LUCI_EXIT_ROUTE_PACKAGE_NAMES,
            LUCI_EXIT_ROUTE_RELEASE_BASE_URL,
            "LuCI Exit Route",
        ),
    ):
        ensure_release_packages(cfg, routers, names, release_url, label)
    for router in routers:
        sync_router_packages(cfg, router, router_openwrt_version(cfg, router))
    print("OK: package caches replaced and router packages synchronized")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=(
            "Generate router and server files from templates " "defined in config.json"
        )
    )
    ap.add_argument(
        "--skip-direct-downloads",
        action="store_true",
        help=(
            "do not download national DNS zones or dynamic country/ASN IP sets "
            "(static entries stay in main.txt and direct.txt would be empty, so "
            "generation rejects this flag; the server guard needs both lists)"
        ),
    )
    ap.add_argument(
        "--update-packages",
        action="store_true",
        help=(
            "delete packages/cache and router APK copies; preserve packages/local, "
            "then distribute fresh releases and local APKs; do not generate configs"
        ),
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help=(
            "rotate mesh/exit WireGuard/AmneziaWG private keys (changes tunnel identity; "
            "requires coordinated redeploy); access secrets are preserved"
        ),
    )
    args = ap.parse_args()

    if args.skip_direct_downloads:
        ap.error(
            "--skip-direct-downloads cannot produce a validated guard "
            "configuration: direct.txt would be empty and the server guard "
            "requires both lists; run generation without it"
        )

    validate_package_layout()
    cfg = load_json_config(CONFIG_PATH)
    country_domains = {} if args.update_packages else refresh_country_domains()
    cfg_data = build_config_data(cfg, country_domains=country_domains)
    routers = cfg_data.routers
    if not args.update_packages:
        ensure_example_router_dir()

    if not routers:
        die("no routers defined in config")

    if args.update_packages:
        if args.force:
            ap.error("--update-packages cannot be combined with generation flags")
        refresh_all_packages(cfg_data, routers)
        return

    validate_material_layout(cfg_data)

    # Resolve external packages before touching existing generated trees.
    # Their download can fail independently of configuration generation.
    for names, release_url, label in (
        (AWG_PACKAGE_NAMES, AWG_RELEASE_BASE_URL, "AWG2"),
        (CIDR_SQUASH_PACKAGE_NAMES, CIDR_SQUASH_RELEASE_BASE_URL, "CIDR-squash"),
        (
            LUCI_EXIT_ROUTE_PACKAGE_NAMES,
            LUCI_EXIT_ROUTE_RELEASE_BASE_URL,
            "LuCI Exit Route",
        ),
    ):
        ensure_release_packages(cfg_data, routers, names, release_url, label)

    # Compare the whole regeneration with the previous output. Compare only after full generation.
    if GENERATED_ROOT.is_symlink():
        die(f"refusing to remove symlink: {GENERATED_ROOT}")
    roots = [GENERATED_ROOT]
    previous_files = snapshot_files(roots)
    try:
        with mute_intermediate_changes():
            remove_path(GENERATED_ROOT)
            for router in routers:
                shutil.copytree(EXAMPLE_ROUTER_DIR, router.path)

            for router in routers:
                sync_router_packages(
                    cfg_data,
                    router,
                    router_openwrt_version(cfg_data, router),
                )

            generate_args = []
            if args.force:
                generate_args.append("--force")

            generate_main(generate_args, country_domains=country_domains, cfg=cfg_data)
            print("OK: generation finished successfully")

            ensure_ssh_keys_main([])
            validate_main([], country_domains=country_domains)
    finally:
        # Also report partial changes if generation or validation fails.
        report_file_changes(previous_files, snapshot_files(roots))


if __name__ == "__main__":
    main()
