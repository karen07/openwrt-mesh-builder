#!/usr/bin/env python3
"""Summarize EXIT traffic or export time series for plotting (CSV)."""

import argparse
import csv
import sqlite3
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("traffic/traffic.sqlite"))
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--group-by", choices=("ip", "subnet", "exit"), default="ip")
    parser.add_argument("--ip")
    parser.add_argument("--exit")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument(
        "--series", action="store_true", help="per-EXIT interval rates, CSV"
    )
    parser.add_argument(
        "--active", action="store_true", help="active IPs by subnet or EXIT, CSV"
    )
    parser.add_argument(
        "--health", action="store_true", help="CPU, RAM, conntrack and WAN rates, CSV"
    )
    parser.add_argument(
        "--metrics", action="store_true", help="host metrics and counter rates, CSV"
    )
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error("database does not exist; run collect_traffic.py first")
    db = sqlite3.connect(f"{args.db.resolve().as_uri()}?mode=ro", uri=True)
    params = [int(time.time() - args.hours * 3600)]
    where = "ts>=?"
    if args.exit:
        where += " AND exit=?"
        params.append(args.exit)
    if args.active:
        group = "subnet" if args.group_by == "subnet" else "exit"
        sql = (
            f"SELECT exit,ts,{group} AS group_name,count(DISTINCT ip) AS active_ips "
            f"FROM traffic_rates WHERE {where} AND packets>0 "
            f"GROUP BY exit,ts,{group} ORDER BY ts,exit,group_name"
        )
    elif args.health:
        sql = f"SELECT * FROM host_health WHERE {where} ORDER BY ts,exit"
    elif args.metrics:
        sql = (
            f"SELECT exit,ts,metric,value,per_second FROM metric_rates WHERE {where} "
            "ORDER BY ts,exit,metric"
        )
    else:
        if args.ip:
            where += " AND ip=?"
            params.append(args.ip)
        group = args.group_by
        if args.series:
            # Keep intervals per EXIT: independent clocks and sample gaps must
            # not be treated as simultaneous measurements.
            sql = f"""SELECT exit,ts,seconds,{group} AS group_name,direction,
                       sum(bytes) AS bytes,sum(packets) AS packets,
                       sum(bps)/1000000 AS mbps,sum(pps) AS pps
                       FROM traffic_rates WHERE {where} AND (ts-seconds)>=?
                       GROUP BY exit,ts,seconds,{group},direction
                       ORDER BY ts,exit,group_name,direction"""
            params.append(params[0])
        else:
            sql = f"""SELECT {group} AS group_name,
                       sum(CASE WHEN direction='rx' THEN bytes ELSE 0 END) AS download_bytes,
                       sum(CASE WHEN direction='tx' THEN bytes ELSE 0 END) AS upload_bytes,
                       sum(packets) AS packets FROM traffic_rates WHERE {where} AND (ts-seconds)>=?
                       GROUP BY {group} ORDER BY sum(bytes) DESC LIMIT ?"""
            params.extend((params[0], args.top))
    cursor = db.execute(sql, params)
    writer = csv.writer(sys.stdout)
    writer.writerow([col[0] for col in cursor.description])
    writer.writerows(cursor)


if __name__ == "__main__":
    main()
