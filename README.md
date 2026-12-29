# SQL Performance Lab

Query tuning, stored procedures and data reconciliation on 11.6 million NYC taxi trips, built in
both PostgreSQL 17 and Oracle Database Free.

## Results

Median of 5 runs. Both versions of every query return the same rows.

| Query | PostgreSQL before | after | Oracle before | after |
|---|---|---|---|---|
| 1. One day's revenue | 779 ms | 41 ms | 1,512 ms | 8 ms |
| 2. One zone's monthly revenue | 310 ms | 22 ms | 271 ms | 9 ms |
| 3. Disputed trips above their zone's average | 28,520 ms | 7.9 ms | 439 ms | 13 ms |
| 4. Latest 50 disputed trips | 428 ms | 1.0 ms | 264 ms | 2.9 ms |
| 5. Latest 3 trips per zone | 6,762 ms | 4.0 ms | 2,000 ms | 12 ms |

The slow versions were written as tuning exercises. Compare before and after within one database,
not PostgreSQL against Oracle: Oracle Free is limited to 2 CPU threads and 2 GB of RAM.

## What I learned

- **The same slow SQL can behave very differently.** In query 3, PostgreSQL ran a correlated subquery
  71 times and took 28.5 s. Oracle rewrote it as a join by itself and took 0.4 s.
- **The same fix does not always carry over.** The query 5 rewrite took PostgreSQL to 4 ms, but Oracle
  still read all 11 million index entries. Matching the sort to the index column order cut that to 785.
- **One fast run is not proof.** Query 3 in Oracle later slowed from 14 ms to 245 ms, because a wrong
  row estimate made it switch to a full table scan.

The reasoning for each query is in [tuning/notes.md](tuning/notes.md), and the execution plans are in
[tuning/results](tuning/results).

## What is in the repo

| Folder | Contents |
|---|---|
| `load/` | Python loader: `COPY` for PostgreSQL, batched `executemany` for Oracle |
| `postgres/`, `oracle/` | Tables, views and the `refresh_daily` procedure for each database |
| `shared/` | Window function queries: rolling average, month-on-month change, zone ranking |
| `tuning/` | Before and after queries, indexes, benchmark script, plans and notes |
| `reconcile/` | Script that checks both databases hold the same data |

## Reconciliation

`reconcile/reconcile.py` compares counts, sums and null counts per month. Where a month differs, it
drills down to the day and then to the exact trip and column. It also checks the `daily_revenue`
summary table against the trips it was built from. It writes a CSV report and exits with `0` for a
match, `1` for differences and `2` if the check could not run.

To prove it works, `demo_break_oracle.sql` deletes 10 trips and changes one fare in Oracle. The
script's report is in [reconcile/sample_report.csv](reconcile/sample_report.csv).

```
2026-10     4,366,078 trips  MISMATCH
1 day(s) differ: 2026-10-15
  2026-10-15: 10 missing in Oracle, 1 with different values
oracle    22,279 day/zone totals: 6 MISMATCH
```

**Known limit:** trips are compared one by one only when a month's totals differ, so two errors that
cancel out exactly would be missed.

## Run it yourself

You need Docker and Python. The passwords below are for local use only.

1. Start the databases:
   ```
   docker run -d --name postgres-lab -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=devpass -e POSTGRES_DB=taxi -v pg-data:/var/lib/postgresql/data postgres:17
   docker run -d --name oracle-lab -p 127.0.0.1:1521:1521 -e ORACLE_PASSWORD=devpass -e APP_USER=taxi -e APP_USER_PASSWORD=devpass -v oracle-data:/opt/oracle/oradata gvenzl/oracle-free:23
   ```
2. In Oracle, as `system` on service `FREEPDB1`, allow the app user to read execution plans:
   ```sql
   GRANT SELECT_CATALOG_ROLE TO taxi;
   ```
3. Download the August, September and October 2026 Yellow Taxi files and the Taxi Zone Lookup Table
   from the [TLC trip record page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) into
   `data/`.
4. Run `01_schema.sql`, `02_views.sql` and `03_procedures.sql` in each database. The Oracle procedures
   file uses `/` separators, so run it with SQL*Plus.
5. Install the packages, then load each month:
   ```
   python -m pip install -r requirements.txt
   python load/load.py --month 2026-08
   python load/load.py --month 2026-09
   python load/load.py --month 2026-10
   ```
6. Fill the summary table in each database:
   ```sql
   CALL refresh_daily(DATE '2026-08-01', DATE '2026-11-01');
   ```
7. Run the benchmark and the reconciliation:
   ```
   python tuning/benchmark.py --target postgres
   python tuning/benchmark.py --target oracle
   python reconcile/reconcile.py
   ```

Data: NYC Taxi and Limousine Commission trip records.
