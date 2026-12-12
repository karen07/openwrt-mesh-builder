#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import argparse
from pathlib import Path

from tools.cli_common import command_from_argv
from tools.config_io import load_json_config
from tools.default import CONFIG_PATH, ROUTER_VERSION_COMMAND, SSH_TIMEOUT
from tools.process import die
from tools.remote_exec import run_and_print_captured_remote
from tools.router_order import RouterDef, build_router_order


def run_on_router(
    router: RouterDef,
    command: str,
    ssh_timeout: int = SSH_TIMEOUT,
    config_path: str | Path = CONFIG_PATH,
) -> bool:
    return run_and_print_captured_remote(
        router.ssh_host,
        (router.ssh_host,),
        command,
        ssh_timeout=ssh_timeout,
        config_path=config_path,
    )


def run_on_all_routers(
    routers: list[RouterDef],
    command: str,
    ssh_timeout: int = SSH_TIMEOUT,
    config_path: str | Path = CONFIG_PATH,
) -> int:
    had_error = False

    for router in routers:
        if not run_on_router(
            router, command, ssh_timeout=ssh_timeout, config_path=config_path
        ):
            had_error = True

    return 1 if had_error else 0


def show_router_versions(
    routers: list[RouterDef],
    ssh_timeout: int = SSH_TIMEOUT,
    config_path: str | Path = CONFIG_PATH,
) -> int:
    return run_on_all_routers(
        routers,
        ROUTER_VERSION_COMMAND,
        ssh_timeout=ssh_timeout,
        config_path=config_path,
    )


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=(
            "Run command on routers in order: "
            "all non-mesh routers, then mesh_hubs except main_router, then main_router"
        )
    )
    ap.add_argument(
        "--ssh-timeout",
        type=int,
        default=SSH_TIMEOUT,
        help=f"SSH connect timeout in seconds (default: {SSH_TIMEOUT})",
    )
    ap.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="remote command to run; if omitted, show OpenWrt versions",
    )
    return ap.parse_args()


def main() -> None:
    args = parse_args()

    cfg = load_json_config(CONFIG_PATH)
    routers = build_router_order(cfg)

    if not routers:
        die("no routers defined in config")

    if args.command:
        rc = run_on_all_routers(
            routers=routers,
            command=command_from_argv(args.command),
            ssh_timeout=args.ssh_timeout,
            config_path=CONFIG_PATH,
        )
    else:
        rc = show_router_versions(
            routers=routers,
            ssh_timeout=args.ssh_timeout,
            config_path=CONFIG_PATH,
        )

    sys.exit(rc)


if __name__ == "__main__":
    main()
