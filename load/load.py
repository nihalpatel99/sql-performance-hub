"""Load NYC yellow taxi data into PostgreSQL and Oracle.

Usage (from the repo root):
    python load/load.py --month 2026-10
    python load/load.py --month 2026-10 --target postgres
    python load/load.py --month 2026-10 --reset      # empties trips first
"""
import argparse
import csv
import io
import os
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

DATA = Path(__file__).resolve().parent.parent / "data"
BATCH = 50_000
MONEY = pa.decimal128(10, 2)

# table column -> (Parquet column, type)
COLUMNS = {
    "pickup_at": ("tpep_pickup_datetime", pa.timestamp("s")),
    "dropoff_at": ("tpep_dropoff_datetime", pa.timestamp("s")),
    "pu_location_id": ("PULocationID", pa.int32()),
    "do_location_id": ("DOLocationID", pa.int32()),
    "passenger_count": ("passenger_count", pa.int16()),
    "payment_type": ("payment_type", pa.int16()),
    "trip_distance": ("trip_distance", MONEY),
    "fare_amount": ("fare_amount", MONEY),
    "tip_amount": ("tip_amount", MONEY),
    "tolls_amount": ("tolls_amount", MONEY),
    "total_amount": ("total_amount", MONEY),
}
TRIP_COLS = ["trip_id", *COLUMNS]
ZONE_COLS = ["location_id", "borough", "zone_name", "service_zone"]


# ---------- read and clean once, so both databases get identical values ----------

def id_range(month):
    """2026-10 -> IDs 202610000000100 to 202610999999999."""
    base = int(month.replace("-", "")) * 1_000_000_000
    return base + 1, base + 999_999_999


def read_trips(month):
    path = DATA / f"yellow_tripdata_{month}.parquet"
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    raw = pq.read_table(path, columns=[src for src, _ in COLUMNS.values()])

    first_id, _ = id_range(month)
    out = {"trip_id": pa.array(range(first_id, first_id + raw.num_rows), pa.int64())}
    for name, (src, target) in COLUMNS.items():
        col = raw[src]
        if target == MONEY:
            # Round floats to 2 decimals here, not separately in each database
            col = pc.round(col.cast(pa.float64()), 2).cast(MONEY)
        elif pa.types.is_timestamp(target):
            col = pc.floor_temporal(col, unit="second").cast(target)
        else:
            col = col.cast(target)
        out[name] = col
    return pa.table(out)


def read_zones():
    path = DATA / "taxi_zone_lookup.csv"
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [
            (int(r["LocationID"]), r["Borough"] or None, r["Zone"] or None, r["service_zone"] or None)
            for r in csv.DictReader(f)
        ]


# ---------- PostgreSQL ----------

def load_postgres(month, trips, zones, reset):
    import psycopg

    with psycopg.connect(
        host=os.getenv("PG_HOST", "localhost"),
        port=os.getenv("PG_PORT", "5432"),
        dbname=os.getenv("PG_DB", "taxi"),
        user=os.getenv("PG_USER", "postgres"),
        password=os.getenv("PG_PASSWORD", "devpass"),
    ) as con:
        with con.cursor() as cur:
            if reset:
                cur.execute("TRUNCATE trips")
            cur.execute("SELECT count(*) FROM zones")
            if cur.fetchone()[0] == 0:
                cur.executemany("INSERT INTO zones VALUES (%s, %s, %s, %s)", zones)

            cur.execute("SELECT count(*) FROM trips WHERE trip_id BETWEEN %s AND %s", id_range(month))
            if cur.fetchone()[0]:
                raise SystemExit(f"PostgreSQL already has {month}. Use --reset to reload.")

            options = pacsv.WriteOptions(include_header=False)
            with cur.copy(f"COPY trips ({', '.join(TRIP_COLS)}) FROM STDIN (FORMAT csv)") as copy:
                for batch in trips.to_batches(max_chunksize=BATCH):
                    buf = io.BytesIO()
                    pacsv.write_csv(batch, buf, options)
                    copy.write(buf.getvalue())
        con.commit()

        con.autocommit = True  # VACUUM cannot run inside a transaction
        con.execute("VACUUM ANALYZE zones")
        con.execute("VACUUM ANALYZE trips")
        return con.execute(
            "SELECT count(*), sum(total_amount) FROM trips WHERE trip_id BETWEEN %s AND %s",
            id_range(month),
        ).fetchone()


# ---------- Oracle ----------

def load_oracle(month, trips, zones, reset):
    import oracledb

    oracledb.defaults.fetch_decimals = True  # return exact totals, not floats
    num, ts = oracledb.DB_TYPE_NUMBER, oracledb.DB_TYPE_TIMESTAMP
    types = [ts if c in ("pickup_at", "dropoff_at") else num for c in TRIP_COLS]
    binds = ", ".join(f":{i}" for i in range(1, len(TRIP_COLS) + 1))
    insert = f"INSERT INTO trips ({', '.join(TRIP_COLS)}) VALUES ({binds})"

    with oracledb.connect(
        user=os.getenv("ORA_USER", "taxi"),
        password=os.getenv("ORA_PASSWORD", "devpass"),
        dsn=os.getenv("ORA_DSN", "localhost:1521/FREEPDB1"),
    ) as con:
        with con.cursor() as cur:
            if reset:
                cur.execute("TRUNCATE TABLE trips")
            cur.execute("SELECT count(*) FROM zones")
            if cur.fetchone()[0] == 0:
                cur.executemany(
                    f"INSERT INTO zones ({', '.join(ZONE_COLS)}) VALUES (:1, :2, :3, :4)", zones
                )

            cur.execute("SELECT count(*) FROM trips WHERE trip_id BETWEEN :1 AND :2", id_range(month))
            if cur.fetchone()[0]:
                raise SystemExit(f"Oracle already has {month}. Use --reset to reload.")

            done = 0
            for batch in trips.to_batches(max_chunksize=BATCH):
                rows = list(zip(*(col.to_pylist() for col in batch.columns)))
                cur.setinputsizes(*types)  # needed when a column is all NULL in a batch
                cur.executemany(insert, rows)
                done += len(rows)
                print(f"  Oracle: {done:,} / {trips.num_rows:,}", end="\r", flush=True)
            print()
            con.commit()  # one commit, so a failed load leaves nothing behind

            for table in ("ZONES", "TRIPS"):
                cur.execute("BEGIN DBMS_STATS.GATHER_TABLE_STATS(USER, :1); END;", [table])
            cur.execute(
                "SELECT count(*), sum(total_amount) FROM trips WHERE trip_id BETWEEN :1 AND :2",
                id_range(month),
            )
            return cur.fetchone()


# ---------- run ----------

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--month", required=True, help="for example 2026-10")
    p.add_argument("--target", choices=["postgres", "oracle", "both"], default="both")
    p.add_argument("--reset", action="store_true", help="empty the trips table first")
    args = p.parse_args()

    print(f"Reading {args.month} ...")
    trips, zones = read_trips(args.month), read_zones()
    expected = (trips.num_rows, pc.sum(trips["total_amount"]).as_py())
    print(f"{'File':<11}{expected[0]:>12,} rows   total {expected[1]:>16,.2f}")

    loaders = {"postgres": load_postgres, "oracle": load_oracle}
    targets = list(loaders) if args.target == "both" else [args.target]
    ok = True
    for name in targets:
        start = time.perf_counter()
        rows, total = loaders[name](args.month, trips, zones, args.reset)
        match = (int(rows), total) == expected
        ok = ok and match
        print(
            f"{name:<11}{int(rows):>12,} rows   total {total:>16,.2f}   "
            f"{'MATCH' if match else 'MISMATCH'}   {time.perf_counter() - start:.0f}s"
        )
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()