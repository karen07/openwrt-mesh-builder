#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True
import argparse
import shlex
import shutil
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path

from tools.config_io import load_json_config
from tools.default import CONFIG_PATH
from tools.git_utils import git_short
from tools.layout import server_exit_dir
from tools.process import die, need
from tools.remote_exec import run_interactive_ssh, run_ssh, scp_paths_interactive
from tools.remote_hosts import SERVER_SSH_MODE_CHOICES, server_ssh_hosts
from tools.secrets import assert_no_markers, decrypt_tree
from tools.targets import selected_servers


class DeployError(Exception):
    pass


class ConnectionFailed(DeployError):
    """The initial SSH connection failed; another alias may be tried."""


class SubmittedError(DeployError):
    """The remote apply may have run; do not retry on another SSH alias."""


DEFAULT_SSH_CONNECT_TIMEOUT_SEC = 5


def server_deploy_version() -> str:
    deploy_time = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    return f"{git_short()} {deploy_time}\n"


def project_root() -> Path:
    return Path(__file__).resolve().parent


def resolve_config_path(config_path: str) -> Path:
    path = Path(config_path)
    if path.is_absolute():
        return path
    return project_root() / path


def copy_server_tree(src: Path, dst: Path) -> None:
    entries = [
        path
        for path in sorted(src.iterdir(), key=lambda p: p.name)
        if not path.name.startswith(".")
    ]

    if not entries:
        raise DeployError(f"no files to copy in server directory: {src}")

    for path in entries:
        target = dst / path.name
        if path.is_dir():
            shutil.copytree(path, target)
        elif path.is_file():
            shutil.copy2(path, target)
        else:
            raise DeployError(f"unsupported server tree entry: {path}")


def bootstrap(name, host, src, config_path, *, connect_timeout):
    auth_file = src / "root/.ssh/authorized_keys"
    if not auth_file.is_file() or auth_file.is_symlink():
        raise DeployError(
            f"missing generated SSH key: {auth_file}; run generate_configs.py"
        )
    assert_no_markers([auth_file])
    keys = auth_file.read_text(encoding="utf-8").splitlines()
    if not any(key.strip() for key in keys):
        raise DeployError(f"empty generated SSH key: {auth_file}")
    # Send the existing stdlib helper over stdin, not a second staging tree.
    # Only public keys are included; AWG material is transferred after bootstrap.
    helper = (project_root() / "tools/server_deploy_guard.py").read_text(
        encoding="utf-8"
    )
    program = (
        'namespace = {"__name__": "owmb_bootstrap"}\n'
        f'exec(compile({helper!r}, "server_deploy_guard.py", "exec"), namespace)\n'
        "try:\n"
        f'    namespace["authorize"]({name!r}, {keys!r})\n'
        "except Exception as error:\n"
        '    print(f"ERROR: {error}", file=namespace["sys"].stderr)\n'
        "    raise SystemExit(1)\n"
    )
    print(f"==> {name}: check environment and install SSH keys", flush=True)
    rc = run_interactive_ssh(
        host,
        "python3 -",
        config_path=config_path,
        connect_timeout=connect_timeout,
        input_data=program.encode("utf-8"),
    )
    if rc == 255:
        raise ConnectionFailed(f"initial SSH connection failed via {host}: {rc}")
    if rc:
        raise DeployError(f"SSH bootstrap failed for {name} via {host}: {rc}")
    rc, _, err = run_ssh(
        host, "true", ssh_timeout=connect_timeout, config_path=config_path
    )
    if rc:
        raise DeployError(
            f"SSH key authentication failed via {host}: {err.strip() or rc}"
        )
    print(f"OK: {name}: non-interactive SSH verified", flush=True)


def check_connection(host, config_path, *, connect_timeout):
    rc = run_interactive_ssh(
        host,
        "true",
        config_path=config_path,
        connect_timeout=connect_timeout,
    )
    if rc == 255:
        raise ConnectionFailed(f"initial SSH connection failed via {host}: {rc}")
    if rc:
        raise DeployError(f"SSH connection check failed via {host}: {rc}")


def stage_server_files(name: str, src: Path, tmp_root: Path, config_path: Path) -> Path:
    stage = tmp_root / ("owmb-stage-" + uuid.uuid4().hex)
    stage.mkdir(parents=True, mode=0o700)

    copy_server_tree(src, stage)

    root_dir = stage / "root"
    root_dir.mkdir(exist_ok=True)
    (root_dir / "deploy_version").write_text(
        server_deploy_version(),
        encoding="utf-8",
    )

    # Never overwrite the remote authorized_keys through scp or staged activation.
    (root_dir / ".ssh/authorized_keys").unlink(missing_ok=True)
    decrypt_tree([stage], config_path=config_path)
    assert_no_markers([stage])

    return stage


def upload_stage(name, host, stage, config_path, *, connect_timeout):
    shutil.copy2(project_root() / "tools/server_deploy_guard.py", stage / "helper.py")
    remote = "/root/" + stage.name
    rc = scp_paths_interactive(
        [stage], host, "/root", config_path=config_path, connect_timeout=connect_timeout
    )
    if rc:
        # A partial upload may contain decrypted configuration. Try to remove it.
        try:
            cleanup_stage(host, remote, config_path, connect_timeout=connect_timeout)
        except DeployError as error:
            print(f"WARNING: {error}", file=sys.stderr)
        raise DeployError(f"stage upload failed for {name} via {host}: {rc}")
    return remote


def stage_command(name, host, remote, mode, config_path, *, connect_timeout):
    cmd = shlex.join(["python3", remote + "/helper.py", mode, name, remote])
    rc = run_interactive_ssh(
        host, cmd, config_path=config_path, connect_timeout=connect_timeout
    )
    if rc == 255 and mode == "prepare":
        raise SubmittedError(
            f"SSH lost during preparation of {name}; inspect {remote} before retrying"
        )
    if rc:
        raise DeployError(f"{mode} failed for {name} via {host}: {rc}")


def cleanup_stage(host, remote, config_path, *, connect_timeout):
    rc = run_interactive_ssh(
        host,
        shlex.join(["rm", "-rf", "--", remote]),
        config_path=config_path,
        connect_timeout=connect_timeout,
    )
    if rc:
        raise DeployError(f"staging cleanup failed on {host}: inspect {remote}")


def submit_stage(name, host, remote, mode, config_path, *, connect_timeout):
    unit = Path(remote).name
    # Undeploy removes the generated SSH key; use the existing independent
    # SSH connection to receive the result rather than reconnecting afterwards.
    flags = ["--wait", "--pipe"] if mode == "remove" else ["--no-block"]
    command = shlex.join(
        [
            "systemd-run",
            "--unit=" + unit,
            *flags,
            "--property=Type=oneshot",
            "--property=TimeoutStartSec=45min",
            "python3",
            remote + "/helper.py",
            mode,
            name,
            remote,
        ]
    )
    rc = run_interactive_ssh(
        host, command, config_path=config_path, connect_timeout=connect_timeout
    )
    if rc:
        if mode == "remove" and rc != 255:
            raise SubmittedError(f"remove failed: {name}; inspect output and {unit}")
        raise SubmittedError(
            f"submission status uncertain: {name}; inspect journalctl -u {unit}"
        )
    if mode == "remove":
        return
    print(f"==> Remote {mode} unit: {unit}; waiting for completion", flush=True)
    result = shlex.quote("/run/" + unit + ".result")
    probe = (
        f"if test -f {result}; then cat {result}; else "
        f"systemctl show -p ActiveState -p Job {shlex.quote(unit)}.service; "
        f"if test -f {result}; then cat {result}; fi; fi"
    )
    deadline = time.monotonic() + 2700
    while time.monotonic() < deadline:
        rc, out, err = run_ssh(
            host,
            probe,
            ssh_timeout=connect_timeout,
            config_path=config_path,
        )
        if rc:
            print(
                f"WARNING: {name}: SSH result check: {err.strip() or rc}",
                file=sys.stderr,
            )
        else:
            lines = out.strip().splitlines()
            status = lines[-1] if lines else ""
            if status in ("0", "1"):
                log_rc = run_interactive_ssh(
                    host,
                    shlex.join(["journalctl", "-u", unit, "--no-pager"]),
                    config_path=config_path,
                    connect_timeout=connect_timeout,
                )
                if log_rc:
                    print(
                        f"WARNING: cannot read journal for {unit}: {log_rc}",
                        file=sys.stderr,
                    )
                if status == "0":
                    return
                raise SubmittedError(
                    f"remote {mode} failed: {name}; inspect journalctl -u {unit}"
                )
            state = dict(line.split("=", 1) for line in lines if "=" in line)
            if not state.get("ActiveState") or (
                state["ActiveState"] in ("inactive", "failed")
                and state.get("Job", "") in ("", "0")
            ):
                raise SubmittedError(
                    f"remote {mode} ended without result: {name}; inspect journalctl -u {unit}"
                )
        time.sleep(5)
    raise SubmittedError(
        f"remote {mode} result unavailable: {name}; inspect journalctl -u {unit}; "
        "do not retry blindly"
    )


def deploy_one_to_host(
    name: str,
    host: str,
    *,
    config_path: Path,
    connect_timeout: int,
    mode: str = "apply",
) -> None:
    src = server_exit_dir(name)
    print(f"\n==> {name}: {mode} via {host}", flush=True)
    if mode == "apply":
        bootstrap(name, host, src, config_path, connect_timeout=connect_timeout)
    else:
        check_connection(host, config_path, connect_timeout=connect_timeout)
    with tempfile.TemporaryDirectory(
        prefix=f".server-deploy-{name}-", dir=Path.cwd()
    ) as tmp:
        print(f"==> {name}: upload configuration", flush=True)
        stage = stage_server_files(name, src, Path(tmp), config_path)
        remote = upload_stage(
            name, host, stage, config_path, connect_timeout=connect_timeout
        )
        try:
            if mode == "check":
                print(f"==> {name}: preflight and dependency check", flush=True)
                stage_command(
                    name,
                    host,
                    remote,
                    "check-ready",
                    config_path,
                    connect_timeout=connect_timeout,
                )
            else:
                print(f"==> {name}: preflight and prepare dependencies", flush=True)
                stage_command(
                    name,
                    host,
                    remote,
                    "prepare",
                    config_path,
                    connect_timeout=connect_timeout,
                )
        except SubmittedError:
            # Preparation may still be using this stage after an SSH interruption.
            raise
        except Exception:
            try:
                cleanup_stage(
                    host, remote, config_path, connect_timeout=connect_timeout
                )
            except DeployError as error:
                print(f"WARNING: {error}", file=sys.stderr)
            raise
        if mode == "check":
            cleanup_stage(host, remote, config_path, connect_timeout=connect_timeout)
            return
        print(f"==> {name}: activate mesh", flush=True)
        submit_stage(
            name, host, remote, mode, config_path, connect_timeout=connect_timeout
        )


def undeploy_one_to_host(
    name: str,
    host: str,
    *,
    config_path: Path,
    connect_timeout: int,
) -> None:
    print(f"\n==> Undeploying {name} from {host}", flush=True)
    check_connection(host, config_path, connect_timeout=connect_timeout)
    with tempfile.TemporaryDirectory(prefix=".server-undeploy-", dir=Path.cwd()) as tmp:
        stage = Path(tmp) / ("owmb-stage-" + uuid.uuid4().hex)
        stage.mkdir(mode=0o700)
        remote = upload_stage(
            name, host, stage, config_path, connect_timeout=connect_timeout
        )
        try:
            stage_command(
                name,
                host,
                remote,
                "check-remove",
                config_path,
                connect_timeout=connect_timeout,
            )
        except Exception:
            cleanup_stage(host, remote, config_path, connect_timeout=connect_timeout)
            raise
        submit_stage(
            name, host, remote, "remove", config_path, connect_timeout=connect_timeout
        )


def undeploy_one(
    name: str,
    *,
    config_path: Path,
    server_ssh_mode: str,
    connect_timeout: int,
) -> str:
    src = server_exit_dir(name)

    if not src.is_dir():
        raise DeployError(f"missing server directory: {src}")

    errors: list[str] = []
    hosts = server_ssh_hosts(name, server_ssh_mode)
    if server_ssh_mode == "auto":
        hosts = tuple(reversed(hosts))

    for idx, host in enumerate(hosts):
        if idx > 0:
            print(f"==> Trying fallback SSH host for {name}: {host}")
        try:
            undeploy_one_to_host(
                name,
                host,
                config_path=config_path,
                connect_timeout=connect_timeout,
            )
            print(f"==> OK: {name} undeployed via {host}; no reboot")
            return host
        except ConnectionFailed as e:
            errors.append(str(e))
            print(f"WARNING: {e}", file=sys.stderr)

    raise DeployError(f"all SSH hosts failed for {name}: " + "; ".join(errors))


def deploy_one(
    name: str,
    *,
    config_path: Path,
    server_ssh_mode: str,
    connect_timeout: int,
    mode: str = "apply",
) -> str:
    src = server_exit_dir(name)

    if not src.is_dir():
        raise DeployError(f"missing server directory: {src}")

    errors: list[str] = []
    hosts = server_ssh_hosts(name, server_ssh_mode)
    if server_ssh_mode == "auto":
        hosts = tuple(reversed(hosts))

    for idx, host in enumerate(hosts):
        if idx > 0:
            print(f"==> Trying fallback SSH host for {name}: {host}")
        try:
            deploy_one_to_host(
                name,
                host,
                config_path=config_path,
                connect_timeout=connect_timeout,
                mode=mode,
            )
            print(f"==> OK: {name} {mode} via {host}")
            return host
        except ConnectionFailed as e:
            errors.append(str(e))
            print(f"WARNING: {e}", file=sys.stderr)

    raise DeployError(f"all SSH hosts failed for {name}: " + "; ".join(errors))


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Deploy or undeploy generated exit-server files over scp/ssh.",
    )
    parser.add_argument(
        "servers",
        nargs="*",
        help="server names to deploy/undeploy; defaults to all generated servers",
    )
    parser.add_argument(
        "--config",
        default=str(CONFIG_PATH),
        help="path to JSON config file (default: config.json)",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--check",
        action="store_true",
        help="preflight only; no installation or key changes",
    )
    modes.add_argument(
        "--undeploy",
        action="store_true",
        help=(
            "stop and remove only this project's files and network state; no reboot; "
            "requires independent SSH management access"
        ),
    )
    parser.add_argument(
        "--server-ssh-mode",
        choices=SERVER_SSH_MODE_CHOICES,
        default="auto",
        help=(
            "server SSH alias mode: auto tries server_<name> first "
            "then server_<name>_node; node/public force one alias"
        ),
    )
    parser.add_argument(
        "--ssh-connect-timeout",
        type=int,
        default=DEFAULT_SSH_CONNECT_TIMEOUT_SEC,
        metavar="SECONDS",
        help=(
            "ConnectTimeout passed to interactive ssh/scp calls; "
            f"default: {DEFAULT_SSH_CONNECT_TIMEOUT_SEC}"
        ),
    )
    args = parser.parse_args(argv)
    if args.ssh_connect_timeout < 1:
        die("--ssh-connect-timeout must be a positive integer")
    return args


def main(argv: list[str]) -> None:
    args = parse_args(argv)
    need("scp", "ssh")
    config_path = resolve_config_path(args.config)
    cfg = load_json_config(config_path)

    servers = selected_servers(cfg, args.servers)
    if not servers:
        die("no servers selected")

    print("Selected servers:")
    for name in servers:
        print(f"  {name}")

    if args.undeploy:
        print("Mode: undeploy")
    elif args.check:
        print("Mode: preflight only")
    else:
        print("Mode: deploy (install missing dependencies and apply configuration)")

    completed: dict[str, str] = {}
    failed: dict[str, str] = {}
    mode = "check" if args.check else "apply"
    operation = "undeploy" if args.undeploy else mode

    for name in servers:
        try:
            if args.undeploy:
                host = undeploy_one(
                    name,
                    config_path=config_path,
                    server_ssh_mode=args.server_ssh_mode,
                    connect_timeout=args.ssh_connect_timeout,
                )
            else:
                host = deploy_one(
                    name,
                    mode=mode,
                    config_path=config_path,
                    server_ssh_mode=args.server_ssh_mode,
                    connect_timeout=args.ssh_connect_timeout,
                )
            completed[name] = host
        except DeployError as e:
            reason = str(e)
            failed[name] = reason
            print(f"==> FAIL: {name}: {reason}", file=sys.stderr)
        except SystemExit as e:
            # Helpers used while preparing one server may call die().  Once the
            # operation loop has started, treat that as a failure of this
            # server and continue with the remaining servers.
            code = e.code if isinstance(e.code, int) else 1
            reason = f"{operation} aborted with exit code {code}"
            failed[name] = reason
            print(f"==> FAIL: {name}: {reason}", file=sys.stderr)
        except Exception as e:
            reason = f"unexpected error: {e}"
            failed[name] = reason
            print(f"==> FAIL: {name}: {reason}", file=sys.stderr)

    print()
    print(f"=== {operation.upper()} SUMMARY ===")
    print(f"succeeded: {len(completed)}")
    print(f"failed: {len(failed)}")
    print()

    if failed:
        print("failed on:")
        for name, reason in failed.items():
            print(f"  {name}: {reason}")
        sys.exit(1)

    print(f"all servers completed {operation} successfully")
    sys.exit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
