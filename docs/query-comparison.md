# ReelShelf query comparison

Reproduce with `make inspect-sql`. The dataset contains 100 owners,
20,000 watchlist entries and 2,000 refresh sessions.

| Operation | ORM behavior | Handwritten SQL | Decision |
|---|---|---|---|
| List entries | Separate count and ordered page queries | Same filters and ordering | Keep both queries to preserve total on empty pages. |
| Owner summary | One aggregate query | COUNT, FILTER and AVG | Keep the ORM query; it expresses the same calculation. |
| Revoke family | Transaction lock followed by a conditional UPDATE | Measures the UPDATE only | Keep the lock for concurrency correctness. |

| Statement | Observed scan or index | Execution time | Observation |
|---|---|---:|---|
| Count | Bitmap Index Scan + Bitmap Heap Scan | 0.048 ms | The owner index found 200 entries. The status filter kept 100 watched entries. |
| Page | Backward Index Scan on `ix_entries_owner_created_id` | 0.026 ms | The index supplied the requested order without a separate sort. The scan produced 40 matching rows for `OFFSET 20 LIMIT 20` and filtered out 39 others. |
| Summary | Bitmap Index Scan + Bitmap Heap Scan | 0.073 ms | PostgreSQL read all 200 entries for the owner to compute the aggregates. |
| Revoke update | Bitmap Index Scan on `ix_refresh_sessions_family_id` + Bitmap Heap Scan | 0.215 ms | The update matched 19 active rows and skipped one previously revoked row. The timing covers the update only. |