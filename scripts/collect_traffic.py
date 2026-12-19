#!/usr/bin/env python3
"""Pull missing EXIT traffic snapshots over the existing SSH aliases."""

import argparse
import gzip
import os
import selectors
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

sys.dont_write_bytecode = True
from pathlib import Path as _Path

sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))
from tools.config_io import load_json_config
from tools.default import CONFIG_PATH, TRAFFIC_DB_PATH
from tools.remote_exec import ssh_config_args
from tools.remote_hosts import server_ssh_hosts
from tools.targets import selected_servers
from tools.traffic import import_history, open_db
from tools.traffic_names import refresh_names

CONNECT_TIMEOUT = 10
IDLE_TIMEOUT = 60


def history_command(since):
    # The size header and cat use exactly the same list of published files.
    return f"""set -e
export LC_ALL=C
set --
for file in /var/lib/mesh-traffic/*.tsv.gz; do
    [ -f "$file" ] || continue
    stamp=${{file##*/}}
    stamp=${{stamp%%.*}}
    if [ "$stamp" -gt {int(since)} ]; then
        set -- "$@" "$file"
    fi
done
if [ "$#" -eq 0 ]; then
    printf '0\\n'
else
    sizes=$(stat -c %s -- "$@")
    total=$(printf '%s\\n' "$sizes" | awk '{{n+=$1}} END {{printf "%.0f",n}}')
    printf '%s\\n' "$total"
    cat -- "$@"
fi"""


def receive(host, since, path, update, stop, idle_timeout=IDLE_TIMEOUT):
    args = [
        "ssh",
        *ssh_config_args(CONFIG_PATH),
        "-T",
        "-n",
        "-o",
        f"ConnectTimeout={CONNECT_TIMEOUT}",
        "-o",
        "BatchMode=yes",
        "-o",
        "ServerAliveInterval=15",
        "-o",
        "ServerAliveCountMax=3",
        host,
        history_command(since),
    ]
    with (
        path.open("wb") as output,
        tempfile.TemporaryFile() as errors,
        subprocess.Popen(args, stdout=subprocess.PIPE, stderr=errors) as proc,
        selectors.DefaultSelector() as selector,
    ):
        selector.register(proc.stdout, selectors.EVENT_READ)
        last = time.monotonic()
        started = last
        expected = None
        received = 0
        header = b""
        eof = False
        try:
            while not (eof and proc.poll() is not None):
                if stop.is_set():
                    raise RuntimeError("cancelled")
                if time.monotonic() - last >= idle_timeout:
                    raise RuntimeError(f"no download progress for {idle_timeout:g}s")
                if eof:
                    stop.wait(0.25)
                    continue
                if not selector.select(0.25):
                    continue
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    eof = True
                    continue
                last = time.monotonic()
                if expected is None:
                    header, sep, chunk = (header + chunk).partition(b"\n")
                    if len(header) > 20 or (sep and not header.isdigit()):
                        raise RuntimeError("invalid history size header")
                    if not sep:
                        continue
                    expected = int(header)
                    started = last
                received += len(chunk)
                if received > expected:
                    raise RuntimeError("history exceeds announced size")
                output.write(chunk)
                update(received, expected, last - started)
            if proc.returncode:
                errors.seek(0)
                detail = errors.read(4096).decode(errors="replace").strip()
                raise RuntimeError(detail or f"ssh exited with code {proc.returncode}")
            if expected is None or received != expected:
                raise RuntimeError(f"incomplete history: {received}/{expected} bytes")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def progress_text(received, total, elapsed):
    rate = received / max(elapsed, 0.001)
    ratio = received / total if total else 1
    filled = int(20 * ratio)
    bar = "#" * filled + "-" * (20 - filled)
    eta = f"{(total - received) / rate:.0f}s" if rate else "?"
    return (
        f"[{bar}] {ratio:5.1%} {received / 1048576:.2f}/{total / 1048576:.2f} MiB "
        f"{rate / 1024:.1f} KiB/s ETA {eta}"
    )


class Progress:
    def __init__(self, names):
        self.status = dict.fromkeys(names, "queued")
        self.lock = threading.Lock()
        self.tty = sys.stderr.isatty()
        self.rows = 0
        self.last = 0

    def set(self, name, text):
        with self.lock:
            self.status[name] = text

    def clear(self):
        if self.rows:
            sys.stderr.write(f"\x1b[{self.rows}A\x1b[J")
            self.rows = 0

    def render(self):
        now = time.monotonic()
        if now - self.last < (0.5 if self.tty else 10):
            return
        self.last = now
        with self.lock:
            lines = [f"{name}: {text}" for name, text in self.status.items()]
        if self.tty:
            self.clear()
            width = max(1, shutil.get_terminal_size().columns - 1)
            lines = [line[:width] for line in lines]
            self.rows = len(lines)
        print(*lines, sep="\n", file=sys.stderr, flush=True)

    def log(self, text, failed=False):
        self.clear()
        print(text, file=sys.stderr if failed else sys.stdout, flush=True)


def collect_cycle(db, names, mode):
    cursors = {
        name: db.execute(
            "SELECT coalesce(max(ts),0) FROM samples WHERE exit=?", (name,)
        ).fetchone()[0]
        for name in names
    }
    progress = Progress(names)
    stop = threading.Event()
    failed = False
    with tempfile.TemporaryDirectory(prefix="owmb-traffic-") as directory:

        def pull(name, path):
            errors = []
            for host in server_ssh_hosts(name, mode):
                if stop.is_set():
                    raise RuntimeError("cancelled")
                progress.set(name, f"connecting via {host}")

                def update(received, total, elapsed):
                    progress.set(name, progress_text(received, total, elapsed))

                try:
                    receive(host, cursors[name], path, update, stop)
                    progress.set(name, "downloaded")
                    return errors
                except (OSError, RuntimeError) as exc:
                    errors.append(f"{host}: {exc}")
            raise RuntimeError("; ".join(errors))

        with ThreadPoolExecutor(max_workers=min(8, max(1, len(names)))) as pool:
            pending = {}
            for index, name in enumerate(names):
                path = Path(directory) / f"{index}.gz"
                pending[pool.submit(pull, name, path)] = (name, path)
            try:
                while pending:
                    progress.render()
                    done, _ = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
                    for future in done:
                        name, path = pending.pop(future)
                        try:
                            for error in future.result():
                                progress.log(
                                    f"{name}: {error}; fallback succeeded", True
                                )
                            progress.set(name, "importing into SQLite")
                            progress.render()
                            with gzip.open(path, "rt", encoding="utf-8") as history:
                                count = import_history(db, name, history)
                            progress.set(name, f"complete: {count} new snapshots")
                            progress.log(f"{name}: {count} new snapshots")
                        except (
                            ValueError,
                            RuntimeError,
                            OverflowError,
                            sqlite3.Error,
                            OSError,
                            EOFError,
                            zlib.error,
                        ) as exc:
                            progress.set(name, "failed")
                            progress.log(f"{name}: {exc}", True)
                            failed = True
                        finally:
                            path.unlink(missing_ok=True)
            finally:
                stop.set()
                progress.clear()
                sys.stderr.flush()
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=TRAFFIC_DB_PATH, type=Path)
    parser.add_argument("--servers", default="")
    parser.add_argument(
        "--server-ssh-mode", choices=("auto", "node", "public"), default="auto"
    )
    parser.add_argument("--watch", action="store_true", help="repeat every minute")
    args = parser.parse_args()
    os.umask(0o077)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = open_db(args.db)
    try:
        while True:
            cfg = load_json_config(CONFIG_PATH)
            refresh_names(db, cfg)
            names = selected_servers(cfg, [args.servers] if args.servers else [])
            failed = collect_cycle(db, names, args.server_ssh_mode)
            if not args.watch:
                return int(failed)
            time.sleep(60)
    except KeyboardInterrupt:
        return 130
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
