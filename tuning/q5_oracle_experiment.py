"""Oracle query 5: find a version that stops after 3 rows per zone.

Usage (from the repo root, after benchmark.py --target oracle):
    python tuning/q5_oracle_experiment.py

Creates one temporary index (ix_q5_test) and drops it at the end.
Saves everything to tuning/results/oracle/q5_experiment.txt
"""
import re
import statistics
import time

from benchmark import HERE, Oracle, read_statements

ROW_LIMIT = """SELECT t.pu_location_id, t.trip_id, t.pickup_at, t.total_amount
FROM zones z
CROSS JOIN LATERAL (
  SELECT /*+ {hint} */ pu_location_id, trip_id, pickup_at, total_amount
  FROM trips
  WHERE pu_location_id = z.location_id
  ORDER BY {order}
  FETCH FIRST 3 ROWS ONLY
) t
ORDER BY t.pu_location_id, t.pickup_at DESC, t.trip_id DESC"""

ROW_NUMBER = """SELECT t.pu_location_id, t.trip_id, t.pickup_at, t.total_amount
FROM zones z
CROSS JOIN LATERAL (
  SELECT * FROM (
    SELECT /*+ {hint} */ pu_location_id, trip_id, pickup_at, total_amount,
           ROW_NUMBER() OVER (ORDER BY {order}) AS rn
    FROM trips
    WHERE pu_location_id = z.location_id
  ) WHERE rn <= 3
) t
ORDER BY t.pu_location_id, t.pickup_at DESC, t.trip_id DESC"""

SHORT = "pickup_at DESC, trip_id DESC"
FULL = "pu_location_id DESC, pickup_at DESC, trip_id DESC"   # same result: one zone at a time
FULL_ASC_ZONE = "pu_location_id, pickup_at DESC, trip_id DESC"
NOW = "INDEX_DESC(trips ix_trips_zone_pickup)"
TEST = "INDEX(trips ix_q5_test)"

VARIANTS = [
    ("A current version", ROW_LIMIT.format(hint=NOW, order=SHORT)),
    ("B zone added to ORDER BY", ROW_LIMIT.format(hint=NOW, order=FULL)),
    ("C ROW_NUMBER", ROW_NUMBER.format(hint=NOW, order=SHORT)),
    ("D ROW_NUMBER, zone added", ROW_NUMBER.format(hint=NOW, order=FULL)),
    ("E DESC index", ROW_LIMIT.format(hint=TEST, order=SHORT)),
    ("F DESC index, zone added", ROW_LIMIT.format(hint=TEST, order=FULL_ASC_ZONE)),
]


def real_plan(db, sql):
    """Plan with real row counts. The extra hint gives a new SQL text, so a fresh cursor."""
    db.command("ALTER SESSION SET statistics_level = ALL")
    db.query(sql.replace("SELECT", "SELECT /*+ GATHER_PLAN_STATISTICS */", 1))
    rows = db.query(
        "SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY_CURSOR(NULL, NULL, 'ALLSTATS LAST'))"
    )
    db.command("ALTER SESSION SET statistics_level = TYPICAL")
    return "\n".join(r[0] or "" for r in rows)


def index_rows(plan):
    """A-Rows (rows really read) for the trips index, or '?' if the plan does not show it."""
    column = None
    for line in plan.splitlines():
        cells = [c.strip() for c in line.split("|")]
        if "A-Rows" in cells:
            column = cells.index("A-Rows")
        elif column and re.search(r"IX_TRIPS_ZONE_PICKUP|IX_Q5_TEST", line):
            return cells[column]
    return "?"


def main():
    db = Oracle()
    if not db.query("SELECT 1 FROM user_indexes WHERE index_name = 'IX_TRIPS_ZONE_PICKUP'"):
        raise SystemExit("Run tuning/benchmark.py --target oracle first, so the indexes exist.")

    print("Creating the temporary index (this can take a minute) ...", flush=True)
    db.command("DROP INDEX IF EXISTS ix_q5_test")
    db.command("CREATE INDEX ix_q5_test ON trips "
               "(pu_location_id, pickup_at DESC, trip_id DESC, total_amount)")
    summary, plans = [], []
    try:
        expected = db.query(read_statements(HERE / "oracle" / "q5_before.sql")[0])
        header = f"{'Version':<28}{'Median ms':>10}{'Index rows read':>18}{'Same rows':>11}"
        print(header)
        summary.append(header)
        for name, sql in VARIANTS:
            times = []
            for _ in range(5):
                start = time.perf_counter()
                rows = db.query(sql)
                times.append((time.perf_counter() - start) * 1000)
            plan = real_plan(db, sql)
            line = (f"{name:<28}{statistics.median(times):>10,.1f}{index_rows(plan):>18}"
                    f"{'yes' if rows == expected else 'NO':>11}")
            print(line, flush=True)
            summary.append(line)
            plans.append(f"\n===== {name} =====\n{plan}")
    finally:
        db.command("DROP INDEX IF EXISTS ix_q5_test")

    out = HERE / "results" / "oracle" / "q5_experiment.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(summary + plans) + "\n", encoding="utf-8")
    print(f"\nTemporary index dropped. Plans saved in {out}")


if __name__ == "__main__":
    main()
