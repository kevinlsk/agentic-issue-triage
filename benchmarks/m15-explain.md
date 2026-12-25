# M15 Query Benchmarks

- PostgreSQL version: PostgreSQL 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1) on x86_64-pc-linux-gnu, compiled by gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0, 64-bit
- pgvector extension version: 0.6.0
- seed: 42
- issues: 500
- documents: 200
- jobs: 100

## Hybrid search EXPLAIN (ANALYZE, BUFFERS)

### historical_issues vector

```
Limit  (cost=51.11..51.23 rows=50 width=198) (actual time=2.692..2.699 rows=50 loops=1)
  Buffers: shared hit=3361
  ->  Sort  (cost=51.11..52.36 rows=500 width=198) (actual time=2.691..2.694 rows=50 loops=1)
        Sort Key: ((embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector))
        Sort Method: top-N heapsort  Memory: 38kB
        Buffers: shared hit=3361
        ->  Seq Scan on historical_issues  (cost=0.00..34.50 rows=500 width=198) (actual time=0.013..2.540 rows=500 loops=1)
              Buffers: shared hit=3361
Planning:
  Buffers: shared hit=1
Planning Time: 0.023 ms
Execution Time: 2.711 ms
```

### historical_issues text

```
Limit  (cost=52.36..52.48 rows=50 width=190) (actual time=2.355..2.361 rows=50 loops=1)
  Buffers: shared hit=27
  ->  Sort  (cost=52.36..53.61 rows=500 width=190) (actual time=2.355..2.357 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 46kB
        Buffers: shared hit=27
        ->  Seq Scan on historical_issues  (cost=0.00..35.75 rows=500 width=190) (actual time=0.023..2.189 rows=500 loops=1)
              Filter: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Buffers: shared hit=27
Planning:
  Buffers: shared hit=1
Planning Time: 0.082 ms
Execution Time: 2.372 ms
```

### documents vector

```
Limit  (cost=21.64..21.77 rows=50 width=207) (actual time=1.036..1.042 rows=50 loops=1)
  Buffers: shared hit=1346
  ->  Sort  (cost=21.64..22.14 rows=200 width=207) (actual time=1.036..1.038 rows=50 loops=1)
        Sort Key: ((embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector))
        Sort Method: top-N heapsort  Memory: 38kB
        Buffers: shared hit=1346
        ->  Seq Scan on documents  (cost=0.00..15.00 rows=200 width=207) (actual time=0.013..0.979 rows=200 loops=1)
              Buffers: shared hit=1346
Planning:
  Buffers: shared hit=1
Planning Time: 0.026 ms
Execution Time: 1.053 ms
```

### documents text

```
Limit  (cost=22.14..22.27 rows=50 width=199) (actual time=0.934..0.940 rows=50 loops=1)
  Buffers: shared hit=12
  ->  Sort  (cost=22.14..22.64 rows=200 width=199) (actual time=0.934..0.936 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 46kB
        Buffers: shared hit=12
        ->  Seq Scan on documents  (cost=0.00..15.50 rows=200 width=199) (actual time=0.009..0.864 rows=200 loops=1)
              Filter: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Buffers: shared hit=12
Planning:
  Buffers: shared hit=1
Planning Time: 0.059 ms
Execution Time: 0.950 ms
```

## Claim query EXPLAIN (ANALYZE, BUFFERS)

```
Limit  (cost=4.16..8.76 rows=10 width=32) (actual time=0.016..0.021 rows=10 loops=1)
  Buffers: shared hit=4
  ->  Merge Append  (cost=4.16..9.22 rows=11 width=32) (actual time=0.016..0.020 rows=10 loops=1)
        Sort Key: triage_jobs.available_at, triage_jobs.created_at
        Buffers: shared hit=4
        ->  Limit  (cost=0.14..5.09 rows=10 width=32) (actual time=0.006..0.008 rows=10 loops=1)
              Buffers: shared hit=2
              ->  Index Scan using triage_jobs_claim_idx on triage_jobs  (cost=0.14..16.46 rows=33 width=32) (actual time=0.005..0.007 rows=10 loops=1)
                    Index Cond: (available_at <= now())
                    Filter: (retry_count < max_retries)
                    Buffers: shared hit=2
        ->  Limit  (cost=4.01..4.01 rows=1 width=32) (actual time=0.010..0.010 rows=0 loops=1)
              Buffers: shared hit=2
              ->  Sort  (cost=4.01..4.01 rows=1 width=32) (actual time=0.010..0.010 rows=0 loops=1)
                    Sort Key: triage_jobs_1.available_at, triage_jobs_1.created_at
                    Sort Method: quicksort  Memory: 25kB
                    Buffers: shared hit=2
                    ->  Seq Scan on triage_jobs triage_jobs_1  (cost=0.00..4.00 rows=1 width=32) (actual time=0.008..0.008 rows=0 loops=1)
                          Filter: ((claimed_at IS NOT NULL) AND (id <> ALL ('{}'::uuid[])) AND (status = 'in_progress'::text) AND (claimed_at <= (now() - '00:05:00'::interval)))
                          Rows Removed by Filter: 100
                          Buffers: shared hit=2
Planning:
  Buffers: shared hit=38
Planning Time: 0.189 ms
Execution Time: 0.034 ms
LockRows  (cost=5.55..5.59 rows=3 width=150) (actual time=0.027..0.032 rows=10 loops=1)
  Buffers: shared hit=12
  ->  Sort  (cost=5.55..5.56 rows=3 width=150) (actual time=0.021..0.022 rows=10 loops=1)
        Sort Key: available_at, created_at
        Sort Method: quicksort  Memory: 26kB
        Buffers: shared hit=2
        ->  Seq Scan on triage_jobs  (cost=0.03..5.53 rows=3 width=150) (actual time=0.005..0.015 rows=10 loops=1)
              Filter: ((id = ANY ('{39150355-ac75-4741-b103-d6b1ae1eccee,34560cd2-d849-44a2-b5b1-6946f5e354da,815b17c4-03fd-40ce-9d16-6869a4d250df,8e08b0f6-e609-4f41-8007-43775eab2072,8dc46d16-a1c3-4099-8868-efb5c87e2851,12d328b7-9078-41c4-8ac9-74f25673bf63,8797f2fd-93d6-47f6-9637-6b156809187c,a09bbd2e-14c6-40b5-93e9-abc0834ce8c8,f340a377-f77d-400e-b1f7-22455e3796ac,f29fc867-471c-4a81-a57b-236e477a23c1}'::uuid[])) AND (((status = ANY ('{pending,failed}'::text[])) AND (available_at <= now()) AND (retry_count < max_retries)) OR ((status = 'in_progress'::text) AND (claimed_at IS NOT NULL) AND (claimed_at <= (now() - '00:05:00'::interval)))))
              Rows Removed by Filter: 90
              Buffers: shared hit=2
Planning:
  Buffers: shared hit=12
Planning Time: 0.084 ms
Execution Time: 0.043 ms
```

## Seqscan-disabled plans

SET LOCAL enable_seqscan = off

### Hybrid search

### historical_issues vector

```
Limit  (cost=260.48..272.03 rows=50 width=198) (actual time=0.175..0.373 rows=40 loops=1)
  Buffers: shared hit=436
  ->  Index Scan using historical_issues_embedding_hnsw on historical_issues  (cost=260.48..375.98 rows=500 width=198) (actual time=0.174..0.367 rows=40 loops=1)
        Order By: (embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector)
        Buffers: shared hit=436
Planning:
  Buffers: shared hit=1
Planning Time: 0.025 ms
Execution Time: 0.384 ms
```

### historical_issues text

```
Limit  (cost=123.18..123.31 rows=50 width=190) (actual time=2.409..2.415 rows=50 loops=1)
  Buffers: shared hit=43
  ->  Sort  (cost=123.18..124.43 rows=500 width=190) (actual time=2.409..2.411 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 46kB
        Buffers: shared hit=43
        ->  Bitmap Heap Scan on historical_issues  (cost=70.82..106.57 rows=500 width=190) (actual time=0.101..2.242 rows=500 loops=1)
              Recheck Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Heap Blocks: exact=27
              Buffers: shared hit=43
              ->  Bitmap Index Scan on historical_issues_tsv_gin  (cost=0.00..70.70 rows=500 width=0) (actual time=0.088..0.089 rows=500 loops=1)
                    Index Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
                    Buffers: shared hit=16
Planning:
  Buffers: shared hit=1
Planning Time: 0.080 ms
Execution Time: 2.430 ms
```

### documents vector

```
Limit  (cost=196.36..209.11 rows=50 width=207) (actual time=0.170..0.370 rows=40 loops=1)
  Buffers: shared hit=549
  ->  Index Scan using documents_embedding_hnsw on documents  (cost=196.36..247.36 rows=200 width=207) (actual time=0.169..0.364 rows=40 loops=1)
        Order By: (embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector)
        Buffers: shared hit=549
Planning:
  Buffers: shared hit=1
Planning Time: 0.025 ms
Execution Time: 0.380 ms
```

### documents text

```
Limit  (cost=61.66..61.79 rows=50 width=199) (actual time=0.968..0.974 rows=50 loops=1)
  Buffers: shared hit=21
  ->  Sort  (cost=61.66..62.16 rows=200 width=199) (actual time=0.967..0.970 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 46kB
        Buffers: shared hit=21
        ->  Bitmap Heap Scan on documents  (cost=39.52..55.02 rows=200 width=199) (actual time=0.047..0.898 rows=200 loops=1)
              Recheck Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Heap Blocks: exact=12
              Buffers: shared hit=21
              ->  Bitmap Index Scan on documents_tsv_gin  (cost=0.00..39.47 rows=200 width=0) (actual time=0.037..0.038 rows=200 loops=1)
                    Index Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
                    Buffers: shared hit=9
Planning:
  Buffers: shared hit=1
Planning Time: 0.076 ms
Execution Time: 0.988 ms
```

### Claim query

```
Limit  (cost=10000000004.17..10000000008.76 rows=10 width=32) (actual time=98.384..98.389 rows=10 loops=1)
  Buffers: shared hit=4
  ->  Merge Append  (cost=10000000004.17..10000000009.22 rows=11 width=32) (actual time=0.042..0.046 rows=10 loops=1)
        Sort Key: triage_jobs.available_at, triage_jobs.created_at
        Buffers: shared hit=4
        ->  Limit  (cost=0.14..5.09 rows=10 width=32) (actual time=0.026..0.029 rows=10 loops=1)
              Buffers: shared hit=2
              ->  Index Scan using triage_jobs_claim_idx on triage_jobs  (cost=0.14..16.46 rows=33 width=32) (actual time=0.018..0.020 rows=10 loops=1)
                    Index Cond: (available_at <= now())
                    Filter: (retry_count < max_retries)
                    Buffers: shared hit=2
        ->  Limit  (cost=10000000004.01..10000000004.01 rows=1 width=32) (actual time=0.015..0.015 rows=0 loops=1)
              Buffers: shared hit=2
              ->  Sort  (cost=10000000004.01..10000000004.01 rows=1 width=32) (actual time=0.013..0.014 rows=0 loops=1)
                    Sort Key: triage_jobs_1.available_at, triage_jobs_1.created_at
                    Sort Method: quicksort  Memory: 25kB
                    Buffers: shared hit=2
                    ->  Seq Scan on triage_jobs triage_jobs_1  (cost=10000000000.00..10000000004.00 rows=1 width=32) (actual time=0.009..0.009 rows=0 loops=1)
                          Filter: ((claimed_at IS NOT NULL) AND (id <> ALL ('{}'::uuid[])) AND (status = 'in_progress'::text) AND (claimed_at <= (now() - '00:05:00'::interval)))
                          Rows Removed by Filter: 100
                          Buffers: shared hit=2
Planning Time: 0.132 ms
JIT:
  Functions: 14
  Options: Inlining true, Optimization true, Expressions true, Deforming true
  Timing: Generation 0.530 ms, Inlining 44.763 ms, Optimization 30.912 ms, Emission 22.674 ms, Total 98.879 ms
Execution Time: 111.066 ms
LockRows  (cost=11.90..11.94 rows=3 width=150) (actual time=0.025..0.030 rows=10 loops=1)
  Buffers: shared hit=21
  ->  Sort  (cost=11.90..11.91 rows=3 width=150) (actual time=0.020..0.021 rows=10 loops=1)
        Sort Key: available_at, created_at
        Sort Method: quicksort  Memory: 26kB
        Buffers: shared hit=11
        ->  Bitmap Heap Scan on triage_jobs  (cost=9.53..11.88 rows=3 width=150) (actual time=0.011..0.014 rows=10 loops=1)
              Recheck Cond: (id = ANY ('{39150355-ac75-4741-b103-d6b1ae1eccee,34560cd2-d849-44a2-b5b1-6946f5e354da,815b17c4-03fd-40ce-9d16-6869a4d250df,8e08b0f6-e609-4f41-8007-43775eab2072,8dc46d16-a1c3-4099-8868-efb5c87e2851,12d328b7-9078-41c4-8ac9-74f25673bf63,8797f2fd-93d6-47f6-9637-6b156809187c,a09bbd2e-14c6-40b5-93e9-abc0834ce8c8,f340a377-f77d-400e-b1f7-22455e3796ac,f29fc867-471c-4a81-a57b-236e477a23c1}'::uuid[]))
              Filter: (((status = ANY ('{pending,failed}'::text[])) AND (available_at <= now()) AND (retry_count < max_retries)) OR ((status = 'in_progress'::text) AND (claimed_at IS NOT NULL) AND (claimed_at <= (now() - '00:05:00'::interval))))
              Heap Blocks: exact=1
              Buffers: shared hit=11
              ->  Bitmap Index Scan on triage_jobs_pkey  (cost=0.00..9.50 rows=10 width=0) (actual time=0.006..0.006 rows=10 loops=1)
                    Index Cond: (id = ANY ('{39150355-ac75-4741-b103-d6b1ae1eccee,34560cd2-d849-44a2-b5b1-6946f5e354da,815b17c4-03fd-40ce-9d16-6869a4d250df,8e08b0f6-e609-4f41-8007-43775eab2072,8dc46d16-a1c3-4099-8868-efb5c87e2851,12d328b7-9078-41c4-8ac9-74f25673bf63,8797f2fd-93d6-47f6-9637-6b156809187c,a09bbd2e-14c6-40b5-93e9-abc0834ce8c8,f340a377-f77d-400e-b1f7-22455e3796ac,f29fc867-471c-4a81-a57b-236e477a23c1}'::uuid[]))
                    Buffers: shared hit=10
Planning Time: 0.100 ms
Execution Time: 0.059 ms
```
