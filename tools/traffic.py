"""EXIT counter snapshots and local SQLite time series (stdlib only)."""

import ipaddress
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    exit TEXT NOT NULL, ts INTEGER NOT NULL, boot TEXT NOT NULL, epoch TEXT NOT NULL,
    PRIMARY KEY (exit, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ip_names (
    ip TEXT PRIMARY KEY, label TEXT NOT NULL, kind TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS subnet_names (
    subnet TEXT PRIMARY KEY, label TEXT NOT NULL, kind TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS counters (
    exit TEXT NOT NULL, ts INTEGER NOT NULL, ip TEXT NOT NULL, subnet TEXT NOT NULL,
    direction TEXT NOT NULL, bytes INTEGER NOT NULL, packets INTEGER NOT NULL,
    PRIMARY KEY (exit, ts, ip, direction)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS metrics (
    exit TEXT NOT NULL, ts INTEGER NOT NULL, metric TEXT NOT NULL, value INTEGER NOT NULL,
    PRIMARY KEY (exit, ts, metric)
) WITHOUT ROWID;
CREATE VIEW IF NOT EXISTS intervals AS
SELECT *, ts - prev_ts AS seconds FROM (
    SELECT *, lag(ts) OVER w AS prev_ts, lag(boot) OVER w AS prev_boot,
           lag(epoch) OVER w AS prev_epoch
    FROM samples WINDOW w AS (PARTITION BY exit ORDER BY ts)
);
CREATE VIEW IF NOT EXISTS traffic_rates AS
SELECT exit, ts, ip, subnet, direction, seconds, bytes, packets,
       8.0 * bytes / seconds AS bps, 1.0 * packets / seconds AS pps
FROM (
    SELECT c.exit, c.ts, c.ip, c.subnet, c.direction, i.seconds,
           c.bytes - coalesce(p.bytes, 0) AS bytes,
           c.packets - coalesce(p.packets, 0) AS packets
    FROM counters c JOIN intervals i USING (exit, ts)
    LEFT JOIN counters p ON p.exit=c.exit AND p.ts=i.prev_ts
        AND p.ip=c.ip AND p.direction=c.direction
    WHERE i.boot=i.prev_boot AND i.epoch=i.prev_epoch AND i.seconds>0
) WHERE bytes>=0 AND packets>=0;
CREATE VIEW IF NOT EXISTS metric_rates AS
SELECT m.exit, m.ts, m.metric, m.value, i.seconds,
       CASE WHEN (m.metric LIKE 'cpu_%' OR m.metric LIKE 'wan_%')
                 AND i.boot=i.prev_boot AND i.seconds>0 AND m.value>=p.value
            THEN 1.0*(m.value-p.value)/i.seconds END AS per_second
FROM metrics m JOIN intervals i USING(exit, ts)
LEFT JOIN metrics p ON p.exit=m.exit AND p.ts=i.prev_ts AND p.metric=m.metric;
CREATE VIEW IF NOT EXISTS active_ips AS
SELECT exit,ts,subnet,count(DISTINCT ip) AS active_ips
FROM traffic_rates WHERE packets>0 GROUP BY exit,ts,subnet;
CREATE VIEW IF NOT EXISTS host_health AS
SELECT exit,ts,
  100.0*(1.0-max(CASE WHEN metric='cpu_idle_ticks' THEN per_second END)
        /nullif(max(CASE WHEN metric='cpu_total_ticks' THEN per_second END),0)) AS cpu_percent,
  100.0*max(CASE WHEN metric='cpu_softirq_ticks' THEN per_second END)
        /nullif(max(CASE WHEN metric='cpu_total_ticks' THEN per_second END),0) AS softirq_percent,
  100.0*(1.0-1.0*max(CASE WHEN metric='ram_available_bytes' THEN value END)
        /nullif(max(CASE WHEN metric='ram_total_bytes' THEN value END),0)) AS ram_percent,
  100.0*max(CASE WHEN metric='conntrack_count' THEN value END)
        /nullif(max(CASE WHEN metric='conntrack_max' THEN value END),0) AS conntrack_percent,
  8.0*max(CASE WHEN metric='wan_rx_bytes' THEN per_second END) AS wan_rx_bps,
  8.0*max(CASE WHEN metric='wan_tx_bytes' THEN per_second END) AS wan_tx_bps
FROM metric_rates GROUP BY exit,ts;
"""


def open_db(path):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def snapshots(lines):
    """Validate complete frames before importing; missing/partial data is not zero."""
    current = None
    for line in lines:
        fields = line.rstrip("\r\n").split("\t")
        kind = fields[0]
        if kind == "S" and len(fields) == 4 and current is None:
            _, ts, boot, epoch = fields
            current = (int(ts), boot, epoch, [], [])
            if current[0] <= 0 or not boot or not epoch:
                raise ValueError("bad snapshot header")
        elif kind == "T" and len(fields) == 5 and current is not None:
            _, address, direction, count, packets = fields
            ip = ipaddress.IPv4Address(address)
            if direction not in ("tx", "rx") or min(int(count), int(packets)) < 0:
                raise ValueError("bad traffic counter")
            subnet = str(ipaddress.IPv4Network(f"{ip}/24", strict=False))
            current[3].append((str(ip), subnet, direction, int(count), int(packets)))
        elif kind == "M" and len(fields) == 3 and current is not None:
            _, metric, value = fields
            current[4].append((metric, int(value)))
        elif kind == "E" and len(fields) == 1 and current is not None:
            yield current
            current = None
        else:
            raise ValueError(f"invalid snapshot record: {kind!r}")
    if current is not None:
        raise ValueError("incomplete snapshot")


def import_history(db, name, lines):
    count = 0
    with db:
        for ts, boot, epoch, traffic, metrics in snapshots(lines):
            result = db.execute(
                "INSERT OR IGNORE INTO samples VALUES(?,?,?,?)", (name, ts, boot, epoch)
            )
            if not result.rowcount:
                continue
            db.executemany(
                "INSERT INTO counters VALUES(?,?,?,?,?,?,?)",
                ((name, ts, *row) for row in traffic),
            )
            db.executemany(
                "INSERT INTO metrics VALUES(?,?,?,?)",
                ((name, ts, *row) for row in metrics),
            )
            count += 1
    return count
