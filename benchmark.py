"""Time each query before and after tuning, and save the execution plans.

Usage (from the repo root):
    python tuning/benchmark.py --target postgres
    python tuning/benchmark.py --target oracle

Steps: drop the tuning indexes, time the "before" queries, create the indexes,
time the "after" queries, and check that both versions return the same rows.
Output goes to tuning/results/<target>/.
"""
import argparse
import os
import re
import statistics
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERIES = ["q1", "q2", "q3", "q4", "q5"]
RUNS = 5
BUDGET_S = 120        # stop repeating a slow query after this many seconds
TIMEOUT_MIN = 15      # give up on a single run after this


class Postgres:
    def __init__(self):
        import psycopg
        self.timeout_error = psycopg.errors.QueryCanceled
        self.con = psycopg.connect(
            host=os.getenv("PG_HOST", "localhost"), port=os.getenv("PG_PORT", "5432"),
            dbname=os.getenv("PG_DB", "taxi"), user=os.getenv("PG_USER", "postgres"),
            password=os.getenv("PG_PASSWORD", "devpass"), autocommit=True,
        )
        self.con.execute(f"SET statement_timeout = '{TIMEOUT_MIN}min'")

    def query(self, sql):
        return self.con.execute(sql).fetchall()

    def command(self, sql):
        self.con.execute(sql)

    def update_stats(self):
        self.con.execute("VACUUM ANALYZE trips")

    def plan(self, sql):
        return "\n".join(r[0] for r in self.con.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql))


class Oracle:
    def __init__(self):
        import oracledb
        oracledb.defaults.fetch_decimals = True
        self.timeout_error = oracledb.Error
        self.con = oracledb.connect(
            user=os.getenv("ORA_USER", "taxi"), password=os.getenv("ORA_PASSWORD", "devpass"),
            dsn=os.getenv("ORA_DSN", "localhost:1521/FREEPDB1"),
        )
        self.cur = self.con.cursor()

    def query(self, sql):
        self.con.call_timeout = TIMEOUT_MIN * 60_000
        try:
            return self.cur.execute(sql).fetchall()
        finally:
            self.con.call_timeout = 0

    def command(self, sql):
        self.cur.execute(sql)

    def update_stats(self):
        self.cur.execute("BEGIN DBMS_STATS.GATHER_TABLE_STATS(USER, 'TRIPS'); END;")

    def plan(self, sql):
        # The hint records real row counts and times for each plan step. It also changes the
        # SQL text, so Oracle cannot reuse the cursor from the timed runs, which has no such data.
        # "^SELECT" is the main SELECT: in these files every nested one is indented.
        hinted = re.sub(r"^SELECT", "SELECT /*+ GATHER_PLAN_STATISTICS */", sql, count=1, flags=re.M)
        self.cur.execute("ALTER SESSION SET statistics_level = ALL")
        self.cur.execute(hinted).fetchall()
        rows = self.cur.execute(
            "SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY_CURSOR(NULL, NULL, 'ALLSTATS LAST'))"
        ).fetchall()
        self.cur.execute("ALTER SESSION SET statistics_level = TYPICAL")
        return "\n".join(r[0] or "" for r in rows)


def read_statements(path):
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if not l.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def measure(db, target, phase, out):
    results = {}
    for q in QUERIES:
        sql = read_statements(HERE / target / f"{q}_{phase}.sql")[0]
        times, rows = [], None
        try:
            while len(times) < RUNS and sum(times) < BUDGET_S:
                start = time.perf_counter()
                rows = db.query(sql)
                times.append(time.perf_counter() - start)
        except db.timeout_error as e:
            if not times and "DPY-4024" not in str(e) and target == "oracle":
                raise  # a real error, not a timeout
            print(f"  {q} {phase}: stopped after {TIMEOUT_MIN} minutes")
            results[q] = (None, 0, None)
            continue
        ms = statistics.median(times) * 1000
        (out / f"{q}_{phase}_plan.txt").write_text(db.plan(sql) + "\n", encoding="utf-8")
        results[q] = (ms, len(times), rows)
        print(f"  {q} {phase}: {ms:,.1f} ms  (median of {len(times)}, {len(rows)} rows)")
    return results


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--target", choices=["postgres", "oracle"], required=True)
    target = p.parse_args().target
    out = HERE / "results" / target
    out.mkdir(parents=True, exist_ok=True)
    db = Postgres() if target == "postgres" else Oracle()

    total = db.query("SELECT COUNT(*) FROM trips")[0][0]
    if not db.query("SELECT COUNT(*) FROM trips WHERE pickup_at >= DATE '2026-10-15' "
                    "AND pickup_at < DATE '2026-10-16'")[0][0]:
        raise SystemExit("No trips on 2026-10-15. Load 2026-10 first.")
    print(f"{target}: {int(total):,} trips")

    print("Before (no tuning indexes)")
    for s in read_statements(HERE / target / "drop_indexes.sql"):
        db.command(s)
    db.update_stats()
    before = measure(db, target, "before", out)

    print("Creating indexes ...")
    for s in read_statements(HERE / target / "create_indexes.sql"):
        db.command(s)
    db.update_stats()
    print("After")
    after = measure(db, target, "after", out)

    lines = [f"# {target}: {int(total):,} trips", "",
             "| Query | Before (ms) | After (ms) | Times faster | Same rows |", "|---|---|---|---|---|"]
    for q in QUERIES:
        b, bn, brows = before[q]
        a, an, arows = after[q]
        same = "not checked" if brows is None or arows is None else ("yes" if brows == arows else "NO")
        limit = f"over {TIMEOUT_MIN} min"
        btxt = f"{b:,.1f} ({bn} runs)" if b else limit
        atxt = f"{a:,.1f} ({an} runs)" if a else limit
        speed = f"{b / a:,.1f}x" if a and b else "n/a"
        lines.append(f"| {q} | {btxt} | {atxt} | {speed} | {same} |")
    report = "\n".join(lines)
    (out / "results.md").write_text(report + "\n", encoding="utf-8")
    print("\n" + report + f"\n\nPlans saved in {out}")


if __name__ == "__main__":
    main()
