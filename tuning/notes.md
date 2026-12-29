# Tuning notes

Dataset: 11,578,854 NYC yellow taxi trips. Times are the median of 5 runs on one laptop, with
both databases in Docker. The slow versions were written as tuning exercises.
Compare before and after within a database, not PostgreSQL against Oracle: Oracle Free is limited
to 2 CPU threads and 2 GB of RAM.

| Query | PostgreSQL before | after | Oracle before | after |
|---|---|---|---|---|
| q1 One day's revenue | 778.7 ms | 40.8 ms | 1,512.4 ms | 8.2 ms |
| q2 One zone's monthly revenue | 309.5 ms | 22.0 ms | 270.8 ms | 9.2 ms |
| q3 Disputed trips above their zone's average | 28,519.5 ms | 7.9 ms | 439.3 ms | 12.7 ms |
| q4 Latest 50 disputed trips | 428.0 ms | 1.0 ms | 263.6 ms | 2.9 ms |
| q5 Latest 3 trips per zone | 6,762.0 ms | 4.0 ms | 1,999.5 ms | 12.0 ms |

## q1 One day's revenue
The slow version wraps `pickup_at` in a function, so an index on that column cannot be used and
the whole table is read. Writing the filter as a date range lets the database read one day only.

**Oracle needed a second attempt.** With an index on `pickup_at` alone, the query still took 549 ms.
The plan showed a full scan of a different index, because using the new one meant about 135,000
table lookups to fetch `total_amount`. Adding `total_amount` to the index gave an index range scan.

## q2 One zone's monthly revenue
The SQL did not change. The new index starts with the zone, then the pickup time, and also holds
`total_amount`, so the query is answered from the index without reading the table.

## q3 Disputed trips above their zone's average
The slow version calculates the zone average in a correlated subquery. PostgreSQL ran it 71
times, once per disputed trip, scanning the whole table each time (`loops=71` in the plan). The rewrite reads the hour once and works out
every average in the same pass with `AVG() OVER (PARTITION BY ...)`.

**Oracle took only 0.4 s on the same slow SQL.** Its plan shows a hash join and a group by: it turned
the subquery into a join by itself and scanned the table twice.

**The Oracle rewrite was not stable at first.** It took 14 ms in one run and 245 ms in a later one,
with the same SQL and index. Oracle estimated 38,807 rows for the hour when there were 11,328, so it
chose a full table scan. An `INDEX` hint fixed the plan at 12.7 ms, and blocks read fell from 96,802
to 11,229. The estimate is still too high (32,819), so the hint is needed. In production I would look
at better statistics or a SQL plan baseline first, because a hint stays even if the data changes.

## q4 Latest 50 disputed trips
The slow version reads the whole table to find 50 rows. PostgreSQL uses a partial index that holds
only disputed trips in date order. Oracle has no partial index, so a function-based index does the
same job: its `CASE` expressions are NULL for other trips, and Oracle leaves all-NULL keys out.

## q5 Latest 3 trips per zone
The slow version numbers every trip in the table, then keeps three per zone. The rewrite uses a
`LATERAL` join to go to each zone's newest trips in the index and stop after three.

**Oracle needed a third attempt.** The plain rewrite took 1,407 ms because Oracle read and sorted
all 11 million index entries. A hint to read the index backwards removed neither the sort nor the
extra reads. Adding the zone to the inner `ORDER BY`, so that it matches the index column order
exactly, cut the entries read from 11 million to 785. See `results/oracle/q5_experiment.txt` for
the six versions tested.
