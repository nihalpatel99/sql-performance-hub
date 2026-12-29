"""Check that PostgreSQL and Oracle hold the same taxi data.

Usage (from the repo root):
    python reconcile/reconcile.py

1. Compare counts, sums and null counts per month.
2. For months that differ, compare each day, then each trip on the days that differ.
3. In each database, compare daily_revenue with the trips it was built from.

Writes reconcile/results/reconciliation_report.csv
Exit code: 0 = everything matches, 1 = differences found, 2 = the check could not run
"""
import argparse
import csv
import os
import sys
import traceback
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

REPORT = Path(__file__).resolve().parent / "results" / "reconciliation_report.csv"
HEADER = ["level", "key", "field", "source_a", "value_a", "source_b", "value_b", "status"]

# One set of SQL runs on both databases, so a difference can only come from the data.
SUMS = ["trip_distance", "fare_amount", "tip_amount", "tolls_amount", "total_amount"]
NULLS = ["dropoff_at", "pu_location_id", "do_location_id", "passenger_count", "payment_type"]
FIELDS = ["row_count"] + [f"sum_{c}" for c in SUMS] + [f"nulls_{c}" for c in NULLS]
METRICS = ", ".join(
    ["COUNT(*)"] + [f"SUM({c})" for c in SUMS] + [f"COUNT(*) - COUNT({c})" for c in NULLS]
)
TRIP_COLS = [
    "trip_id", "pickup_at", "dropoff_at", "pu_location_id", "do_location_id", "passenger_count",
    "payment_type", "trip_distance", "fare_amount", "tip_amount", "tolls_amount", "total_amount",
]


def connect_postgres():
    import psycopg
    return psycopg.connect(
        host=os.getenv("PG_HOST", "localhost"), port=os.getenv("PG_PORT", "5432"),
        dbname=os.getenv("PG_DB", "taxi"), user=os.getenv("PG_USER", "postgres"),
        password=os.getenv("PG_PASSWORD", "devpass"),
    )


def connect_oracle():
    import oracledb
    oracledb.defaults.fetch_decimals = True   # exact values, not floats
    oracledb.defaults.arraysize = 10_000      # fetch many rows per round trip
    return oracledb.connect(
        user=os.getenv("ORA_USER", "taxi"), password=os.getenv("ORA_PASSWORD", "devpass"),
        dsn=os.getenv("ORA_DSN", "localhost:1521/FREEPDB1"),
    )


def fetch(con, sql):
    cur = con.cursor()
    cur.execute(sql)
    rows = cur.fetchall()
    cur.close()
    return rows


def between(column, start, end):
    """start is included, end is not."""
    return f"{column} >= DATE '{start}' AND {column} < DATE '{end}'"


def next_month(d):
    return date(d.year + d.month // 12, d.month % 12 + 1, 1)


def totals(con, date_format, where="1 = 1"):
    """{'2026-10': (row_count, sums..., null counts...)} grouped by month or day."""
    key = f"TO_CHAR(pickup_at, '{date_format}')"
    rows = fetch(con, f"SELECT {key}, {METRICS} FROM trips WHERE {where} GROUP BY {key}")
    return {r[0]: tuple(r[1:]) for r in rows}


class Report:
    def __init__(self):
        self.rows = []
        self.differences = 0

    def add(self, level, key, field, a, value_a, b, value_b, status=None):
        status = status or ("MATCH" if value_a == value_b else "MISMATCH")
        if status != "MATCH":
            self.differences += 1
        self.rows.append([level, key, field, a, value_a, b, value_b, status])

    def save(self):
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        with open(REPORT, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(HEADER)
            w.writerows(self.rows)


def compare_totals(report, level, pg, ora, log_matches):
    """Compare two totals() results. Returns the keys that differ."""
    empty = (0,) + (None,) * len(SUMS) + (0,) * len(NULLS)
    differing = []
    for key in sorted(pg.keys() | ora.keys()):
        a, b = pg.get(key, empty), ora.get(key, empty)
        if a != b:
            differing.append(key)
        for field, x, y in zip(FIELDS, a, b):
            if x != y or log_matches:
                report.add(level, key, field, "postgres", x, "oracle", y)
    return differing


def compare_trips(report, pg, ora, day):
    """Compare every trip on one day and report the exact trip_id and column."""
    where = between("pickup_at", day, date.fromisoformat(day) + timedelta(days=1))
    sql = f"SELECT {', '.join(TRIP_COLS)} FROM trips WHERE {where}"
    a = {int(r[0]): r for r in fetch(pg, sql)}
    b = {int(r[0]): r for r in fetch(ora, sql)}
    found = Counter()
    for trip_id in sorted(a.keys() | b.keys()):
        if trip_id not in b:
            report.add("trip", trip_id, "", "postgres", "present", "oracle", "", "MISSING_IN_ORACLE")
            found["missing in Oracle"] += 1
        elif trip_id not in a:
            report.add("trip", trip_id, "", "postgres", "", "oracle", "present", "MISSING_IN_POSTGRES")
            found["missing in PostgreSQL"] += 1
        elif a[trip_id] != b[trip_id]:
            found["with different values"] += 1
            for col, x, y in zip(TRIP_COLS, a[trip_id], b[trip_id]):
                if x != y:
                    report.add("trip", trip_id, col, "postgres", x, "oracle", y)
    summary = ", ".join(f"{n} {what}" for what, n in found.items())
    print(f"    {day}: {summary or 'no trip-level difference'}")


def loaded_range(pg, ora):
    """First and last loaded months, read from trip_id (202610000000001 -> 2026-10)."""
    ids = []
    for con in (pg, ora):
        ids += [int(v) for v in fetch(con, "SELECT MIN(trip_id), MAX(trip_id) FROM trips")[0] if v is not None]
    if not ids:
        raise RuntimeError("The trips table is empty in both databases. Run load.py first.")
    first, last = (date(v // 10**11, v // 10**9 % 100, 1) for v in (min(ids), max(ids)))
    return first, next_month(last)


def check_daily_revenue(report, name, con, start, end):
    """daily_revenue must equal the trips it summarises, for every day and zone."""
    source = {
        (r[0], r[1]): (r[2], r[3]) for r in fetch(con, f"""
            SELECT TO_CHAR(pickup_at, 'YYYY-MM-DD'), pu_location_id, COUNT(*), SUM(total_amount)
            FROM trips WHERE {between('pickup_at', start, end)}
            GROUP BY TO_CHAR(pickup_at, 'YYYY-MM-DD'), pu_location_id""")
    }
    summary = {
        (r[0], r[1]): (r[2], r[3]) for r in fetch(con, f"""
            SELECT TO_CHAR(trip_date, 'YYYY-MM-DD'), pu_location_id, trips, revenue
            FROM daily_revenue WHERE {between('trip_date', start, end)}""")
    }
    bad = 0
    for key in sorted(source.keys() | summary.keys(), key=str):
        s, d = source.get(key, (0, None)), summary.get(key, (0, None))
        if s != d:
            bad += 1
            label = f"{key[0]} zone {key[1]}"
            for field, x, y in zip(("trips", "revenue"), s, d):
                if x != y:
                    report.add("daily_revenue", label, field, f"{name} trips", x, f"{name} daily_revenue", y)
    if not bad:
        report.add("daily_revenue", f"{start} to {end}", "all days and zones",
                   f"{name} trips", len(source), f"{name} daily_revenue", len(summary))
    print(f"  {name:<9} {len(source):,} day/zone totals: " + (f"{bad:,} MISMATCH" if bad else "MATCH"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--max-days", type=int, default=10,
                   help="compare individual trips on at most this many differing days (default 10)")
    args = p.parse_args()
    report = Report()

    with connect_postgres() as pg, connect_oracle() as ora:
        print("1. Monthly totals (reads both trips tables, so allow a minute or so)", flush=True)
        pg_months, ora_months = totals(pg, "YYYY-MM"), totals(ora, "YYYY-MM")
        bad_months = compare_totals(report, "month", pg_months, ora_months, log_matches=True)
        for m in sorted(pg_months.keys() | ora_months.keys()):
            count = pg_months.get(m, (0,))[0]
            print(f"  {m}  {int(count):>12,} trips  {'MISMATCH' if m in bad_months else 'MATCH'}")

        print("2. Drill-down", flush=True)
        bad_days = []
        for m in bad_months:
            start = date.fromisoformat(m + "-01")
            where = between("pickup_at", start, next_month(start))
            pg_days, ora_days = totals(pg, "YYYY-MM-DD", where), totals(ora, "YYYY-MM-DD", where)
            bad_days += compare_totals(report, "day", pg_days, ora_days, log_matches=False)
        if bad_days:
            print(f"  {len(bad_days)} day(s) differ: {', '.join(bad_days[:5])}{' ...' if len(bad_days) > 5 else ''}")
        else:
            print("  Not needed, every month matches")
        for day in bad_days[:args.max_days]:
            compare_trips(report, pg, ora, day)
        if len(bad_days) > args.max_days:
            skipped = len(bad_days) - args.max_days
            print(f"  {skipped} more differing day(s) not compared trip by trip. Raise --max-days to include them.")

        start, end = loaded_range(pg, ora)
        print(f"3. daily_revenue against trips, {start} up to {end}", flush=True)
        check_daily_revenue(report, "postgres", pg, start, end)
        check_daily_revenue(report, "oracle", ora, start, end)

    report.save()
    if report.differences:
        print(f"\nRESULT: MISMATCH, {report.differences:,} differences. See {REPORT}")
        return 1
    print(f"\nRESULT: MATCH. Report saved to {REPORT}")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception:
        traceback.print_exc()
        print("\nRESULT: the check could not run")
        code = 2
    sys.exit(code)
