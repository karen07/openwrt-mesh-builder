#!/usr/bin/env python3
"""Remote shared-host ownership check and staged activation (stdlib only).

The deploy client uploads this file into a private, unique staging directory.
Never operate on files or interfaces belonging to a different deployment.
"""

import fcntl
import ipaddress
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MANIFEST = Path("/etc/owmb-managed-files.json")
ENV = Path("/etc/awg-server.env")
KEY_LEDGER = Path("/etc/owmb-managed-keys.json")
AUTH = Path("/root/.ssh/authorized_keys")
AWG = Path("/etc/amnezia/amneziawg")
NETWORK = "awg-server-network.service"
BABELD = "owmb-babeld.service"
TARGET = "owmb-mesh.target"
NETWORKD = "systemd-networkd.service"
NETWORK_DIR = Path("/etc/systemd/network")
NETWORKD_FILES = {
    str(NETWORK_DIR / f"00-owmb-{kind}.{ext}")
    for kind, ext in (
        ("node", "netdev"),
        ("node", "network"),
        ("ipip", "netdev"),
        ("ipip", "network"),
        ("awg", "network"),
    )
}
NETWORKD_DIRS = (
    NETWORK_DIR,
    Path("/run/systemd/network"),
    Path("/usr/local/lib/systemd/network"),
    Path("/usr/lib/systemd/network"),
)
TIMERS = ("exit-direct-guard.timer", "mesh-traffic.timer")
WORKERS = ("exit-direct-guard.service", "mesh-traffic.service")
FIXED = {
    "/etc/awg-server.sh",
    "/etc/awg-server.env",
    "/etc/traffic-monitor.sh",
    "/etc/update-ipsets.env",
    "/etc/scripts/update-ipsets.sh",
    "/etc/ipsets/main.txt",
    "/etc/ipsets/direct.txt",
    "/root/deploy.sh",
    "/root/deploy_version",
    "/etc/deploy_version",
    *("/etc/systemd/system/" + unit for unit in (NETWORK, *TIMERS, *WORKERS)),
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def command(*args):
    return subprocess.check_output(args, text=True)


def run(*args):
    subprocess.run(args, check=True)


def read_env(path):
    data = {}
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            data[key] = shlex.split(value)[0] if value else ""
    return data


def awg_names(env):
    return {
        service.removeprefix("awg-quick@").removesuffix(".service")
        for service in env.get("AWG_SERVICES", "").split()
    }


def interfaces(env):
    return awg_names(env) | {env[k] for k in ("NODE_IFACE", "IPIP_IFACE") if env.get(k)}


def legacy_paths(env):
    return (
        FIXED
        | {str(AWG / (name + ".conf")) for name in awg_names(env)}
        | {env["BABELD_CONF"]}
    )


def owned_state(name):
    require(
        not MANIFEST.is_symlink() and not ENV.is_symlink(),
        "mesh ownership path is a symlink",
    )
    if MANIFEST.exists():
        data = json.loads(MANIFEST.read_text())
        require(data["server"] == name, "another mesh deployment owns this host")
        require(
            ENV.is_file(),
            "installed ownership manifest without mesh ENV; repair manually",
        )
        old = read_env(ENV)
        require(
            old.get("SERVER_NAME") == name, "installed mesh ENV disagrees with manifest"
        )
        return old, set(data["files"]) | {"/etc/deploy_version", "/root/deploy_version"}
    if ENV.exists():
        old = read_env(ENV)
        require(
            old.get("SERVER_NAME") == name
            and Path("/etc/awg-server.sh").is_file()
            and "AWG_SERVER_FORWARD" in Path("/etc/awg-server.sh").read_text(),
            "existing awg-server files are not a recognized deployment of this node",
        )
        return old, legacy_paths(old)
    return {}, set()


def planned(stage):
    env = read_env(stage / "etc/awg-server.env")
    require(
        all(p.name in ("etc", "root", "helper.py") for p in stage.iterdir()),
        "unsupported staged top-level path",
    )
    require(
        not any(p.is_symlink() for p in stage.rglob("*")),
        "staged tree contains a symlink",
    )
    files = {
        "/" + str(p.relative_to(stage))
        for p in stage.rglob("*")
        if p.is_file() and p.relative_to(stage).parts[0] in ("etc", "root")
    }
    for filename in ("iptables.rules", "ip6tables.rules", "nat.rules"):
        require(
            "/etc/openwrt-mesh/" + filename in files,
            f"missing generated firewall file: {filename}; run generate_configs.py",
        )
    required = (
        NETWORKD_FILES
        | {
            "/etc/openwrt-mesh/" + name
            for name in ("sysctl.conf", "packages.txt", "versions.env")
        }
        | {"/etc/systemd/system/" + unit for unit in (TARGET, BABELD)}
    )
    required |= {
        f"/etc/systemd/system/awg-quick@{alias}.service.d/owmb-mesh.conf"
        for alias in awg_names(env)
    }
    require((stage / "root/prepare-server.sh").is_file(), "missing preparation script")
    files.discard("/root/prepare-server.sh")
    require(required <= files, f"missing generated files: {sorted(required - files)}")
    require(
        not any(p.endswith(".batch") for p in files),
        "stale batch files; regenerate configs",
    )
    return env, files


def config_values(path, field):
    return [
        v.strip()
        for line in path.read_text().splitlines()
        if "=" in line
        for key, value in [line.split("=", 1)]
        if key.strip() == field
        for v in value.split(",")
        if v.strip()
    ]


def check_routes(routes, prefixes, old_ifaces):
    for route in routes:
        dst = route.get("dst", "default")
        if dst in ("default", "0.0.0.0/0"):
            continue
        network = ipaddress.ip_network(dst, strict=False)
        devices = (
            {route.get("dev")}
            if "multipath" not in route
            else {hop.get("dev") for hop in route["multipath"]}
        )
        if devices and devices <= old_ifaces:
            continue
        for prefix in prefixes:
            require(
                not network.overlaps(prefix),
                f"foreign route {dst} via {devices} overlaps mesh {prefix}",
            )


def check_files(files, owned, root=Path("/")):
    for target in sorted(files | owned):
        require(
            target.startswith(("/etc/", "/root/")) and ".." not in Path(target).parts,
            f"unsafe managed path: {target}",
        )
        p = root / target.lstrip("/")
        require(
            not any(parent.is_symlink() for parent in (p, *p.parents)),
            f"symlink collision: {target}",
        )
        require(
            not p.exists() or (p.is_file() and target in owned),
            f"foreign file collision: {target}",
        )


def check_ports(ports, sockets, active_ports, old_names):
    for line in sockets.splitlines():
        fields = line.split()
        if len(fields) >= 5:
            port = fields[3].rsplit(":", 1)[-1]
            if port.isdigit() and int(port) in ports:
                holders = active_ports.get(int(port), set())
                require(
                    holders and holders <= old_names, f"foreign UDP port in use: {port}"
                )


def check_nat_ports(ports, rules):
    # Docker can publish UDP via DNAT without a listening userspace socket.
    for line in rules.splitlines():
        words = shlex.split(line)
        if "-p" not in words or words[words.index("-p") + 1] not in ("udp", "17"):
            continue
        if "-j" not in words or words[words.index("-j") + 1] not in (
            "DNAT",
            "REDIRECT",
        ):
            continue
        for flag in (
            "--dport",
            "--destination-port",
            "--dports",
            "--destination-ports",
        ):
            if flag not in words:
                continue
            for value in words[words.index(flag) + 1].split(","):
                low, sep, high = value.partition(":")
                if low.isdigit() and (not sep or high.isdigit()):
                    end = int(high) if sep else int(low)
                    require(
                        not any(int(low) <= port <= end for port in ports),
                        f"AWG port overlaps existing UDP DNAT/REDIRECT: {value}",
                    )


def firewall_objects():
    return (
        (
            "iptables",
            "filter",
            "iptables.rules",
            {
                "AWG_SERVER_INPUT",
                "AWG_SERVER_FORWARD",
                "AWG_SERVER_MESH",
                "AWG_SERVER_IN_MESH",
                "AWG_SERVER_TX",
                "AWG_SERVER_RX",
                "AWG_SERVER_RX_LAN",
            },
        ),
        (
            "ip6tables",
            "filter",
            "ip6tables.rules",
            {"AWG_SERVER_INPUT", "AWG_SERVER_IN_MESH"},
        ),
        ("iptables", "nat", "nat.rules", {"AWG_SERVER_NAT"}),
    )


def check_no_chains(old=None, owned=()):
    # During upgrade only the previously installed chain names may exist.
    legacy = {
        "AWG_SERVER_INPUT",
        "AWG_SERVER_FORWARD",
        "AWG_SERVER_MESH",
        "AWG_SERVER_NAT",
    }
    for binary, table, filename, chains in firewall_objects():
        if not shutil.which(binary):
            continue
        allowed = set()
        if old:
            path = Path("/etc/openwrt-mesh") / filename
            if str(path) in owned and path.is_file():
                allowed = {
                    line.split()[0][1:]
                    for line in path.read_text().splitlines()
                    if line.startswith(":")
                }
            else:
                allowed = legacy
        rules = command(binary, "-w", "-t", table, "-S").splitlines()
        conflicts = {c for c in chains - allowed if f"-N {c}" in rules}
        require(
            not conflicts, f"conflicting mesh {table} chains on {binary}: {conflicts}"
        )


def ipset_names(env):
    if not env:
        return set()
    names = {
        env["IPSET_NAME"] + suffix for suffix in ("", "_main", "_next", "_main_next")
    }
    for prefix in env.get("TRAFFIC_RANGES", "").split():
        a, b = prefix.split(".")[:2]
        names.update(
            f"mesh_{direction}_{a}_{b}{suffix}"
            for direction in ("rx", "tx")
            for suffix in ("", "_new")
        )
    return names


def check_old_pid(old):
    if not old:
        return
    path = Path("/run") / (Path(old["BABELD_CONF"]).stem + ".pid")
    if not path.is_file():
        return
    value = path.read_text().splitlines()[0] if path.stat().st_size else ""
    require(value.isdigit() and int(value) > 1, "invalid old Babel PID file")
    proc = Path("/proc") / value
    if proc.exists():
        require(
            (proc / "exe").resolve() == Path("/usr/sbin/babeld").resolve()
            and old["BABELD_CONF"].encode()
            in (proc / "cmdline").read_bytes().split(b"\0"),
            "old Babel PID file points to another process; inspect manually",
        )


def check_interfaces(new, old):
    old_ifaces = interfaces(old)
    existing = {
        link["ifname"]: link.get("linkinfo", {}).get("info_kind")
        for link in json.loads(command("ip", "-j", "-d", "link", "show"))
    }
    for iface in interfaces(new) | old_ifaces:
        require(
            iface not in existing or iface in old_ifaces,
            f"foreign interface collision: {iface}",
        )
        if iface in existing and iface in old_ifaces:
            kinds = (
                {"dummy"}
                if iface == old.get("NODE_IFACE")
                else (
                    {"ipip"}
                    if iface == old.get("IPIP_IFACE")
                    else {"amneziawg", "wireguard"}
                )
            )
            require(
                existing[iface] in kinds,
                f"unexpected type of existing mesh interface: {iface}",
            )
    return existing


def write_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        json.dump(data, handle)
        handle.write("\n")
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def owned_keys(name):
    require(not KEY_LEDGER.is_symlink(), "SSH key ownership ledger is a symlink")
    if not KEY_LEDGER.exists():
        return set()
    data = json.loads(KEY_LEDGER.read_text())
    require(data["server"] == name, "SSH key ledger belongs to another deployment")
    return set(data["keys"])


def check_auth_path():
    require(
        not AUTH.is_symlink() and not AUTH.parent.is_symlink(),
        "authorized_keys path is a symlink",
    )
    require(
        not AUTH.exists() or AUTH.is_file(), "authorized_keys is not a regular file"
    )


def authorize(name, keys):
    with open("/run/owmb-deploy.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_environment()
        owned_state(name)
        previous = owned_keys(name)
        keys = list(dict.fromkeys(line for line in keys if line.strip()))
        require(keys, "no SSH keys provided")
        check_auth_path()
        if not AUTH.parent.exists():
            AUTH.parent.mkdir(mode=0o700)
        if not AUTH.exists():
            AUTH.touch(mode=0o600)
        current = AUTH.read_text()
        added = set(keys) - set(current.splitlines())
        if added:
            with AUTH.open("a") as out:
                if current and not current.endswith("\n"):
                    out.write("\n")
                out.write("".join(key + "\n" for key in keys if key in added))
        write_json(KEY_LEDGER, {"server": name, "keys": sorted(previous | added)})
        print(
            f"OK: SSH keys: {len(added)} added, {len(keys) - len(added)} present",
            flush=True,
        )


def destroy_sets(names):
    if names and shutil.which("ipset"):
        existing = set(command("ipset", "list", "-n").splitlines())
        for name in sorted(names & existing):
            if subprocess.run(["ipset", "destroy", name]).returncode:
                print(f"WARNING: retained referenced ipset {name}", file=sys.stderr)


def check_environment():
    require(os.geteuid() == 0, "deployment requires root")
    require(Path("/run/systemd/system").is_dir(), "systemd is required")
    release = Path("/etc/os-release").read_text().splitlines()
    require(
        any(line in ("ID=ubuntu", 'ID="ubuntu"') for line in release),
        "Ubuntu is required",
    )
    for binary in (
        "apt-get",
        "dpkg-query",
        "ip",
        "ss",
        "networkctl",
        "systemctl",
        "modprobe",
    ):
        require(shutil.which(binary), f"missing required host command: {binary}")
    version = command("systemctl", "--version").split()[1]
    require(version.isdigit() and int(version) >= 248, "systemd >= 248 is required")
    require(
        subprocess.run(["systemctl", "is-active", "--quiet", NETWORKD]).returncode == 0,
        "systemd-networkd must already be active; no automatic migration",
    )
    enabled = subprocess.run(
        ["systemctl", "is-enabled", NETWORKD], capture_output=True, text=True
    )
    require(
        enabled.returncode == 0 and enabled.stdout.strip() == "enabled",
        "systemd-networkd must already be enabled persistently",
    )
    config = Path("/boot") / ("config-" + os.uname().release)
    if config.is_file():
        options = set(config.read_text().splitlines())
        for feature in ("CONFIG_DUMMY", "CONFIG_NET_IPIP", "CONFIG_IP_SET"):
            require(
                f"{feature}=y" in options or f"{feature}=m" in options,
                f"kernel lacks {feature}",
            )


def check_networkd(new, owned):
    # networkd selects the first matching .network file. Reject earlier foreign
    # files conservatively instead of guessing how arbitrary Match sections work.
    expected_names = {Path(path).name for path in NETWORKD_FILES}
    own_links = interfaces(new)
    for directory in NETWORKD_DIRS:
        for path in directory.glob("*.network"):
            if str(path) in owned:
                continue
            if path.is_symlink() and path.resolve() == Path("/dev/null"):
                require(
                    path.name not in expected_names, f"networkd file masked: {path}"
                )
                continue
            require(
                path.name > max(expected_names),
                f"earlier foreign networkd file may match mesh links: {path}",
            )
        for path in directory.glob("*.netdev"):
            if str(path) in owned or (
                path.is_symlink() and path.resolve() == Path("/dev/null")
            ):
                continue
            require(path.name not in expected_names, f"foreign networkd file: {path}")
            names = {name.strip("\"'") for name in config_values(path, "Name")}
            require(
                not (names & own_links), f"foreign networkd device collision: {path}"
            )
        for name in expected_names:
            require(
                not (directory / (name + ".d")).exists(),
                f'foreign networkd drop-in directory: {directory / (name + ".d")}',
            )


def check_unit_dropins(unit, owned):
    for directory in (
        Path("/etc/systemd/system"),
        Path("/run/systemd/system"),
        Path("/usr/local/lib/systemd/system"),
        Path("/usr/lib/systemd/system"),
    ):
        for path in (directory / (unit + ".d")).glob("*.conf"):
            require(str(path) in owned, f"foreign systemd unit drop-in: {path}")


def check_awg_unit(alias, owned):
    unit = f"awg-quick@{alias}.service"
    fragment = command(
        "systemctl", "show", "-p", "FragmentPath", "--value", unit
    ).strip()
    require(
        not fragment
        or Path(fragment).name == "awg-quick@.service"
        or fragment in owned,
        f"foreign AWG instance unit: {unit}",
    )
    check_unit_dropins(unit, owned)


def check(stage, name):
    check_environment()
    new, files = planned(stage)
    require(new["SERVER_NAME"] == name, "staged SERVER_NAME mismatch")
    old, owned = owned_state(name)
    old_ifaces = interfaces(old)
    check_files(files, owned)
    check_networkd(new, owned)
    for unit in (NETWORK, BABELD, TARGET, *TIMERS, *WORKERS):
        check_unit_dropins(unit, owned)
        fragment = command(
            "systemctl", "show", "-p", "FragmentPath", "--value", unit
        ).strip()
        require(
            not fragment or fragment in owned, f"foreign systemd unit collision: {unit}"
        )
    for alias in awg_names(new) | awg_names(old):
        check_awg_unit(alias, owned)
    check_old_pid(old)
    check_interfaces(new, old)
    check_auth_path()
    owned_keys(name)
    prefixes = [ipaddress.ip_network(s) for s in new["EXIT_SUBNETS"].split()]
    prefixes.extend(
        ipaddress.ip_interface(new[k]).network for k in ("NODE_ADDR4", "IPIP_ADDR4")
    )
    ports = set()
    for iface in awg_names(new):
        conf = stage / str(AWG / (iface + ".conf")).lstrip("/")
        for address in config_values(conf, "Address"):
            parsed = ipaddress.ip_interface(address)
            if parsed.version == 4:
                prefixes.append(parsed.network)
        for port in config_values(conf, "ListenPort"):
            require(
                port.isdigit() and 0 < int(port) < 65536, f"invalid listen port: {port}"
            )
            require(int(port) not in ports, f"duplicate AWG port: {port}")
            ports.add(int(port))
    check_routes(
        json.loads(command("ip", "-j", "-4", "route", "show", "table", "all")),
        prefixes,
        old_ifaces,
    )
    active_ports = {}
    if shutil.which("awg"):
        for line in command("awg", "show", "all", "listen-port").splitlines():
            iface, port = line.split()
            active_ports.setdefault(int(port), set()).add(iface)
    check_ports(ports, command("ss", "-H", "-uan"), active_ports, awg_names(old))
    if shutil.which("iptables"):
        check_nat_ports(ports, command("iptables", "-w", "-t", "nat", "-S"))
    # Check new names on both initial installation and upgrades.
    check_no_chains(old, owned)
    if shutil.which("ipset"):
        names = set(command("ipset", "list", "-n").splitlines())
        collisions = names & (ipset_names(new) - ipset_names(old))
        require(not collisions, f"foreign ipset collision: {collisions}")
    print("OK: shared-host preflight passed", flush=True)
    return new, files, old, owned


def stop_mesh(old, owned):
    if not old:
        return
    check_old_pid(old)
    check_interfaces({}, old)
    managed_target = "/etc/systemd/system/" + TARGET in owned
    # Stop own AWG instances before the target can tear down the firewall.
    # This also serializes the first stop of an installation without AWG locks.
    aliases = sorted(awg_names(old))
    for alias in aliases:
        check_awg_unit(alias, owned)
        require(str(AWG / (alias + ".conf")) in owned, f"unowned AWG config: {alias}")
    for unit in (*TIMERS, *WORKERS):
        if (
            command("systemctl", "show", "-p", "LoadState", "--value", unit).strip()
            != "not-found"
        ):
            run("systemctl", "stop", unit)
    for alias in aliases:
        unit = f"awg-quick@{alias}.service"
        if (
            command("systemctl", "show", "-p", "LoadState", "--value", unit).strip()
            != "not-found"
        ):
            subprocess.run(["systemctl", "stop", unit], check=False)
            state = command(
                "systemctl", "show", "-p", "ActiveState", "--value", unit
            ).strip()
            require(state in ("inactive", "failed"), f"AWG unit did not stop: {unit}")
        if alias in check_interfaces({}, old):
            print(
                f"NOTICE: retrying shutdown of owned AWG interface {alias}", flush=True
            )
            run(
                "flock",
                "-w",
                "180",
                "/run/lock/owmb-awg.lock",
                "awg-quick",
                "down",
                alias,
            )
        require(
            alias not in check_interfaces({}, old),
            f"AWG interface still exists: {alias}",
        )
    for unit in (*((TARGET,) if managed_target else ()), NETWORK):
        if (
            command("systemctl", "show", "-p", "LoadState", "--value", unit).strip()
            != "not-found"
        ):
            run("systemctl", "stop", unit)
    # Legacy and partially activated installations need their own idempotent cleanup.
    run("sh", "/etc/awg-server.sh", "network-down")
    if not managed_target:
        # RC3 enabled these directly; RC4 uses only the target at boot.
        for unit in (NETWORK, *TIMERS):
            if (
                command("systemctl", "show", "-p", "LoadState", "--value", unit).strip()
                != "not-found"
            ):
                run("systemctl", "disable", unit)
    # Remove netdev definitions before deleting links, so networkd cannot recreate them.
    # Leave exact .network matches installed until links have been deleted.
    netdevs = {path for path in NETWORKD_FILES & owned if path.endswith(".netdev")}
    for path in netdevs:
        Path(path).unlink(missing_ok=True)
    if netdevs:
        run("networkctl", "reload")
    check_interfaces({}, old)
    for link in json.loads(command("ip", "-j", "-d", "link", "show")):
        if link["ifname"] in (old["NODE_IFACE"], old["IPIP_IFACE"]):
            run("ip", "link", "del", link["ifname"])
    require(
        not (
            interfaces(old)
            & {
                link["ifname"]
                for link in json.loads(command("ip", "-j", "link", "show"))
            }
        ),
        "old mesh interfaces still exist; inspect before replacing configuration",
    )
    check_no_chains()


def check_dependencies(stage):
    run("sh", str(stage / "root/prepare-server.sh"), "check")
    print("OK: dependencies available", flush=True)


def prepare(stage, name):
    with open("/run/owmb-deploy.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(stage, name)
        print("==> Installing missing dependencies", flush=True)
        run("sh", str(stage / "root/prepare-server.sh"), "prepare")
        # Apply repeats preflight under the lock after package hooks have run.
        print("OK: dependencies prepared", flush=True)


def apply(stage, name):
    with open("/run/owmb-deploy.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        new, files, old, owned = check(stage, name)
        run("sh", str(stage / "root/prepare-server.sh"), "verify")
        print("==> Stop previous mesh", flush=True)
        stop_mesh(old, owned)
        print("==> Install generated configuration", flush=True)
        destroy_sets(ipset_names(old) - ipset_names(new))
        # Use the installed old ENV for cleanup before replacing files.
        for target in sorted(owned - files):
            if target not in ("/etc/deploy_version", "/root/deploy_version"):
                Path(target).unlink(missing_ok=True)
        for target in sorted(files):
            path = Path(target)
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(stage / target.lstrip("/"), path)
            if path.parent == AWG:
                path.chmod(0o600)
            elif target in NETWORKD_FILES:
                path.chmod(0o644)
        # Write ownership even if activation fails, to allow a safe retry.
        write_json(MANIFEST, {"server": name, "files": sorted(files)})
        print("==> Start mesh services", flush=True)
        run("sh", "/root/deploy.sh", "activate")
        for unit in (NETWORK, BABELD, TARGET):
            run("systemctl", "is-active", "--quiet", unit)
        aliases = sorted(awg_names(new))
        active = 0
        for alias in aliases:
            unit = f"awg-quick@{alias}.service"
            if subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode:
                print(f"WARNING: AWG service not active: {unit}", file=sys.stderr)
            else:
                active += 1
        require(not aliases or active, "no configured AWG services are active")
        print("OK: mandatory mesh services active", flush=True)


def remove(name):
    with open("/run/owmb-deploy.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old, owned = owned_state(name)
        require(
            old or KEY_LEDGER.exists(), "no recognized mesh installation or key ledger"
        )
        if NETWORKD_FILES & owned:
            check_environment()
        check_files(set(), owned)
        check_auth_path()
        keys = owned_keys(name)
        stop_mesh(old, owned)
        destroy_sets(ipset_names(old))
        for unit in ((TARGET,) if "/etc/systemd/system/" + TARGET in owned else ()):
            if (
                command("systemctl", "show", "-p", "LoadState", "--value", unit).strip()
                != "not-found"
            ):
                run("systemctl", "disable", unit)
        for target in sorted(owned):
            Path(target).unlink(missing_ok=True)
        MANIFEST.unlink(missing_ok=True)
        if old:
            run("systemctl", "daemon-reload")
        if NETWORKD_FILES & owned:
            run("networkctl", "reload")
        if keys and AUTH.is_file():
            # Keep all unrelated lines and their original line endings.
            AUTH.write_bytes(
                b"".join(
                    line
                    for line in AUTH.read_bytes().splitlines(keepends=True)
                    if line.rstrip(b"\r\n").decode("utf-8") not in keys
                )
            )
        if not KEY_LEDGER.exists():
            print("NOTICE: legacy SSH keys retained; original ownership unknown")
        KEY_LEDGER.unlink(missing_ok=True)
        # Retain shared packages/modules, forwarding sysctl and traffic history.
        print("OK: mesh resources and owned SSH keys removed", flush=True)


def main():
    mode, name, stage_arg = sys.argv[1:4]
    stage = Path(stage_arg)
    if mode in ("check", "check-ready"):
        check(stage, name)
        if mode == "check-ready":
            check_dependencies(stage)
        return
    if mode == "prepare":
        prepare(stage, name)
        return
    if mode == "check-remove":
        old, owned = owned_state(name)
        require(
            old or KEY_LEDGER.exists(), "no recognized mesh installation or key ledger"
        )
        if NETWORKD_FILES & owned:
            check_environment()
        check_files(set(), owned)
        check_old_pid(old)
        check_auth_path()
        owned_keys(name)
        check_interfaces({}, old)
        ssh = os.environ.get("SSH_CONNECTION", "").split()
        require(len(ssh) == 4, "undeploy requires an independent SSH management path")
        routes = json.loads(command("ip", "-j", "route", "get", ssh[0]))
        local_ips = {
            addr["local"]
            for link in json.loads(command("ip", "-j", "addr", "show"))
            if link["ifname"] in interfaces(old)
            for addr in link.get("addr_info", [])
        }
        require(
            ssh[2] not in local_ips
            and all(r.get("dev") not in interfaces(old) for r in routes),
            "SSH depends on mesh; undeploy via independent management access",
        )
        return
    result = Path("/run") / (stage.name + ".result")
    status = 1
    try:
        if mode == "apply":
            apply(stage, name)
        elif mode == "remove":
            remove(name)
        else:
            raise RuntimeError("invalid operation")
        status = 0
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
    finally:
        try:
            shutil.rmtree(stage)
        except OSError as error:
            print(f"ERROR: staging cleanup: {error}", file=sys.stderr, flush=True)
            status = 1
        write_json(result, status)
    sys.exit(status)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
