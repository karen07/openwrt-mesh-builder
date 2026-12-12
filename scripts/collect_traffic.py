#!/usr/bin/env python3
"""Pull missing EXIT traffic snapshots over the existing SSH aliases."""

import argparse
import os
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
from tools.config_io import load_json_config
from tools.default import CONFIG_PATH
from tools.remote_exec import run_captured_remote
from tools.remote_hosts import server_ssh_hosts
from tools.targets import selected_servers
from tools.traffic import import_history, open_db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=Path("traffic/traffic.sqlite"), type=Path)
    parser.add_argument("--servers", default="")
    parser.add_argument(
        "--server-ssh-mode", choices=("auto", "node", "public"), default="auto"
    )
    parser.add_argument("--watch", action="store_true", help="repeat every minute")
    args = parser.parse_args()
    names = selected_servers(
        load_json_config(CONFIG_PATH), [args.servers] if args.servers else []
    )
    os.umask(0o077)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = open_db(args.db)
    while True:
        cursors = {
            name: db.execute(
                "SELECT coalesce(max(ts),0) FROM samples WHERE exit=?", (name,)
            ).fetchone()[0]
            for name in names
        }

        def pull(name):
            return run_captured_remote(
                name,
                server_ssh_hosts(name, args.server_ssh_mode),
                f"/etc/traffic-monitor.sh history {cursors[name]}",
                command_timeout=90,
                config_path=CONFIG_PATH,
            )

        failed = False
        with ThreadPoolExecutor(max_workers=min(8, max(1, len(names)))) as pool:
            for name, result in zip(names, pool.map(pull, names)):
                try:
                    if not result.ok:
                        raise RuntimeError(result.error_text())
                    count = import_history(db, name, result.out)
                    print(f"{name}: {count} new snapshots", flush=True)
                except (ValueError, RuntimeError, OverflowError, sqlite3.Error) as exc:
                    print(f"{name}: {exc}", file=sys.stderr, flush=True)
                    failed = True
        if not args.watch:
            return int(failed)
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())
