#!/usr/bin/env python3
"""Install the optional systemd user services for the collector and Grafana."""

import sys

sys.dont_write_bytecode = True
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
import argparse
import os
import pwd
from pathlib import Path

from tools.process import die, need, run_command, run_no_capture

REPO_ROOT = _Path(__file__).resolve().parent.parent
CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME") or "~/.config").expanduser()
UNIT_DIR = CONFIG_HOME / "systemd" / "user"
COLLECTOR_UNIT = "owmb-collector.service"
GRAFANA_UNIT = "owmb-grafana.service"

# Bounded retry: five failed starts within five minutes leave the unit failed.
START_LIMIT = "StartLimitIntervalSec=300\nStartLimitBurst=5\n"
RESTART = "Restart=on-failure\nRestartSec=30s\n"


def quote(value: str) -> str:
    """Quote a path for a systemd unit line; % starts a specifier."""
    return (
        '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'
    )


def working_directory(path: Path) -> str:
    """WorkingDirectory= takes the value literally and strips its ends."""
    text = str(path)
    if text != text.strip() or not text.isprintable():
        die(f"repository path cannot be written to a unit file: {text!r}")
    return text.replace("%", "%%")


def collector_unit() -> str:
    script = REPO_ROOT / "scripts" / "collect_traffic.py"
    return f"""[Unit]
Description=OWMB EXIT traffic collector
{START_LIMIT}
[Service]
Type=simple
WorkingDirectory={working_directory(REPO_ROOT)}
ExecStart={quote(sys.executable)} {quote(str(script))} --watch
{RESTART}KillSignal=SIGINT

[Install]
WantedBy=default.target
"""


def grafana_unit() -> str:
    script = REPO_ROOT / "grafana" / "start.sh"
    return f"""[Unit]
Description=OWMB Grafana
{START_LIMIT}
[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory={working_directory(REPO_ROOT)}
ExecStart={quote(str(script))} start
ExecStop={quote(str(script))} stop
{RESTART}
[Install]
WantedBy=default.target
"""


def differs(path: Path, text: str) -> bool:
    if not path.exists():
        return False
    try:
        return path.read_text(encoding="utf-8") != text
    except (OSError, UnicodeDecodeError):
        return True


def linger_enabled() -> bool:
    user = pwd.getpwuid(os.getuid()).pw_name
    rc, out, err = run_command(
        ["loginctl", "show-user", user, "--property=Linger", "--value"]
    )
    return out.strip() == "yes"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace existing unit files that differ from the generated ones",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    need("systemctl")
    rc, out, err = run_command(["systemctl", "--user", "is-system-running"])
    if out.strip() not in ("running", "degraded", "starting"):
        die(f"systemd user manager is not available: {(err or out).strip()}")

    units = {COLLECTOR_UNIT: collector_unit(), GRAFANA_UNIT: grafana_unit()}
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    for name, text in units.items():
        if not args.force and differs(UNIT_DIR / name, text):
            die(
                f"{UNIT_DIR / name} exists and differs; rerun with --force to replace it"
            )
    for name, text in units.items():
        if args.force or not (UNIT_DIR / name).exists():
            (UNIT_DIR / name).write_text(text, encoding="utf-8")

    run_no_capture(["systemctl", "--user", "daemon-reload"])
    run_no_capture(["systemctl", "--user", "enable", "--now", COLLECTOR_UNIT])
    run_no_capture(["systemctl", "--user", "enable", "--now", GRAFANA_UNIT])
    print(f"Installed {COLLECTOR_UNIT} and {GRAFANA_UNIT} in {UNIT_DIR}")
    print("Status: systemctl --user status owmb-collector owmb-grafana")
    print("Logs: journalctl --user -u owmb-collector -f")
    if not linger_enabled():
        print(
            "WARNING: linger is disabled, so the units start at first login; "
            "enable it with: loginctl enable-linger"
        )


if __name__ == "__main__":
    main()
