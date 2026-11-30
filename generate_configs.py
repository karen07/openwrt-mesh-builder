#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import argparse
from pathlib import Path

from tools.change_report import (
    mute_intermediate_changes,
    report_file_changes,
    snapshot_files,
)
from tools.clean_generated import clean_generated, reject_unsupported_generated_layout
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
    LUCI_EXIT_ROUTE_PACKAGE_NAMES,
    LUCI_EXIT_ROUTE_RELEASE_BASE_URL,
    MIN_OPENWRT_VERSION_TEXT,
    PACKAGE_EXTENSION,
    PACKAGE_SOURCE_ROOT,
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
from tools.layout import server_exit_dir
from tools.packages import apk_canonical_name, remove_package_indexes
from tools.process import die, need, run_checked, run_no_capture
from tools.show_unmanaged import main as show_unmanaged_main
from tools.sync_rules import ensure_router_from_example, sync_router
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


def package_source_dir_from_profile(version: str, profile: DeviceProfile) -> Path:
    return PACKAGE_SOURCE_ROOT / version / profile.board / profile.arch


def router_openwrt_version(cfg: ConfigData, router: RouterDef) -> str:
    return router.openwrt_version or cfg.openwrt_version


def ensure_named_release_packages_for_profile(
    version: str,
    profile: DeviceProfile,
    package_names: list[str],
    release_base_url: str,
    label: str,
) -> None:
    board, arch, target, subtarget = profile_board_arch(profile)

    dst_dir = package_source_dir_from_profile(version, profile)
    dst_dir.mkdir(parents=True, exist_ok=True)
    remove_package_indexes(dst_dir)

    postfix = f"_v{version}_{arch}_{target}_{subtarget}"
    base_url = f"{release_base_url}/v{version}"

    for package_name in package_names:
        simple_dst = dst_dir / f"{package_name}.{PACKAGE_EXTENSION}"

        if simple_dst.is_file() and simple_dst.stat().st_size > 0:
            continue

        release_file_name = f"{package_name}{postfix}.{PACKAGE_EXTENSION}"
        url = f"{base_url}/{release_file_name}"
        tmp_dst = dst_dir / release_file_name

        if not try_download_file(url, tmp_dst):
            die(
                f"failed to download {label} apk package "
                f"{package_name} for {version} {board} {arch}. Tried: {url}"
            )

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


def copy_apk_repo_with_canonical_names(
    src_dir: Path,
    dst_dir: Path,
    expected_arch: str,
) -> None:
    apk_files = sorted(src_dir.glob(f"*.{PACKAGE_EXTENSION}"))

    if not apk_files:
        die(f"no apk packages found in: {src_dir}")

    remove_package_indexes(src_dir)

    src_by_canonical_name: dict[str, Path] = {}
    for src in apk_files:
        canonical_name = apk_canonical_name(src, expected_arch)
        if canonical_name in src_by_canonical_name:
            die(f"duplicate canonical package name: {canonical_name}")
        src_by_canonical_name[canonical_name] = src

    dst_dir.mkdir(parents=True, exist_ok=True)
    remove_package_indexes(dst_dir)

    expected_names = set(src_by_canonical_name)
    for child in sorted(dst_dir.iterdir(), key=lambda p: p.name):
        if child.name not in expected_names:
            remove_path(child)

    for canonical_name, src in sorted(src_by_canonical_name.items()):
        copy_file_if_changed(src, dst_dir / canonical_name)

    remove_package_indexes(dst_dir)


def sync_router_packages(
    cfg: ConfigData,
    router: RouterDef,
    version: str,
) -> None:
    profile = router_device_profile(cfg, router)
    src_dir = package_source_dir_from_profile(version, profile)
    dst_dir = router.path / ROUTER_PACKAGES_DIRNAME
    arch = profile_arch(profile)

    if not src_dir.is_dir():
        die(f"package source directory does not exist: {src_dir}")

    remove_package_indexes(src_dir)

    if sorted(src_dir.glob("*.ipk")):
        die(
            f"ipk packages are not supported; "
            f"OpenWrt >= {MIN_OPENWRT_VERSION_TEXT} uses apk here: {src_dir}"
        )

    copy_apk_repo_with_canonical_names(src_dir, dst_dir, arch)


def remove_all_package_caches() -> None:
    """Remove local APK caches and every generated router package directory."""
    targets = [PACKAGE_SOURCE_ROOT]
    if ROUTERS_ROOT.is_symlink():
        die(f"refusing to clean symlinked router root: {ROUTERS_ROOT}")
    if ROUTERS_ROOT.exists():
        if not ROUTERS_ROOT.is_dir():
            die(f"expected router directory: {ROUTERS_ROOT}")
        for node in sorted(ROUTERS_ROOT.iterdir()):
            if node.name == EXAMPLE_ROUTER_DIR.name:
                continue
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
            "Sync common router files from routers/example to routers "
            "defined in config.json"
        )
    )
    ap.add_argument(
        "--config",
        default=str(CONFIG_PATH),
        help="path to config.json (default: config.json)",
    )
    ap.add_argument(
        "--skip-direct-downloads",
        action="store_true",
        help=(
            "pass --skip-direct-downloads to tools/generate.py and avoid "
            "downloading dynamic country/ASN IP sets or national DNS zones"
        ),
    )
    ap.add_argument(
        "--update-packages",
        action="store_true",
        help=(
            "delete all local package caches and router APK copies, "
            "then download and distribute fresh releases; do not generate configs"
        ),
    )
    ap.add_argument(
        "--clean",
        action="store_true",
        help=(
            "remove generated router/EXIT configs, retaining tunnel keys, "
            "customization(), Access keys and client profiles; do not generate"
        ),
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help=(
            "pass --force to tools/generate.py and regenerate mesh/exit "
            "WireGuard/AmneziaWG keys; access secrets are preserved"
        ),
    )
    ap.add_argument(
        "--details",
        action="store_true",
        help="print full unmanaged report after its sha256 hash when unmanaged content exists",
    )

    args = ap.parse_args()

    country_domains = (
        {}
        if args.clean or args.update_packages or args.skip_direct_downloads
        else refresh_country_domains()
    )
    cfg = load_json_config(Path(args.config))
    cfg_data = build_config_data(cfg, country_domains=country_domains)
    routers = cfg_data.routers
    if not (args.clean or args.update_packages):
        ensure_example_router_dir()

    if not routers:
        die("no routers defined in config")

    if not args.update_packages:
        reject_unsupported_generated_layout(cfg_data)

    if args.clean:
        if any(
            (args.force, args.skip_direct_downloads, args.details, args.update_packages)
        ):
            ap.error("--clean cannot be combined with generation flags")
        clean_generated(cfg_data)
        return

    if args.update_packages:
        if any((args.force, args.skip_direct_downloads, args.details)):
            ap.error("--update-packages cannot be combined with generation flags")
        refresh_all_packages(cfg_data, routers)
        return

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

    # Compare the whole regeneration with the previous output.  Comparing only
    # individual writes would report every file after the automatic --clean.
    roots = [router.path for router in routers]
    roots.extend(server_exit_dir(hub.name) for hub in cfg_data.exit_hubs)
    previous_files = snapshot_files(roots)
    try:
        with mute_intermediate_changes():
            clean_generated(cfg_data)

            for router in routers:
                ensure_router_from_example(EXAMPLE_ROUTER_DIR, router)

            for router in routers:
                sync_router_packages(
                    cfg_data,
                    router,
                    router_openwrt_version(cfg_data, router),
                )

            for router in routers:
                sync_router(EXAMPLE_ROUTER_DIR, router)

            print("OK: router synchronization finished successfully")

            config_arg = str(Path(args.config))

            generate_args = ["--config", config_arg]
            if args.force:
                generate_args.append("--force")
            if args.skip_direct_downloads:
                generate_args.append("--skip-direct-downloads")

            generate_main(generate_args, country_domains=country_domains)
            print("OK: generation finished successfully")

            ensure_ssh_keys_main(["--config", config_arg])
            validate_main(["--config", config_arg], country_domains=country_domains)
    finally:
        # Also report partial changes if generation or validation fails.
        report_file_changes(previous_files, snapshot_files(roots))

    show_unmanaged_args = ["--config", config_arg]
    if args.details:
        show_unmanaged_args.append("--details")
    show_unmanaged_main(show_unmanaged_args)


if __name__ == "__main__":
    main()
