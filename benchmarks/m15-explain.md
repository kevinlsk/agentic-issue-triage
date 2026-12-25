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
Limit  (cost=51.11..51.23 rows=50 width=198) (actual time=2.665..2.672 rows=50 loops=1)
  Buffers: shared hit=3361
  ->  Sort  (cost=51.11..52.36 rows=500 width=198) (actual time=2.664..2.667 rows=50 loops=1)
        Sort Key: ((embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector))
        Sort Method: top-N heapsort  Memory: 38kB
        Buffers: shared hit=3361
        ->  Seq Scan on historical_issues  (cost=0.00..34.50 rows=500 width=198) (actual time=0.013..2.510 rows=500 loops=1)
              Buffers: shared hit=3361
Planning:
  Buffers: shared hit=1
Planning Time: 0.022 ms
Execution Time: 2.684 ms
```

### historical_issues text

```
Limit  (cost=52.36..52.48 rows=50 width=190) (actual time=2.365..2.371 rows=50 loops=1)
  Buffers: shared hit=27
  ->  Sort  (cost=52.36..53.61 rows=500 width=190) (actual time=2.364..2.366 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 47kB
        Buffers: shared hit=27
        ->  Seq Scan on historical_issues  (cost=0.00..35.75 rows=500 width=190) (actual time=0.024..2.198 rows=500 loops=1)
              Filter: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Buffers: shared hit=27
Planning:
  Buffers: shared hit=1
Planning Time: 0.083 ms
Execution Time: 2.382 ms
```

### documents vector

```
Limit  (cost=21.64..21.77 rows=50 width=207) (actual time=1.049..1.056 rows=50 loops=1)
  Buffers: shared hit=1346
  ->  Sort  (cost=21.64..22.14 rows=200 width=207) (actual time=1.049..1.051 rows=50 loops=1)
        Sort Key: ((embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector))
        Sort Method: top-N heapsort  Memory: 38kB
        Buffers: shared hit=1346
        ->  Seq Scan on documents  (cost=0.00..15.00 rows=200 width=207) (actual time=0.014..0.993 rows=200 loops=1)
              Buffers: shared hit=1346
Planning:
  Buffers: shared hit=1
Planning Time: 0.025 ms
Execution Time: 1.066 ms
```

### documents text

```
Limit  (cost=22.14..22.27 rows=50 width=199) (actual time=0.937..0.944 rows=50 loops=1)
  Buffers: shared hit=12
  ->  Sort  (cost=22.14..22.64 rows=200 width=199) (actual time=0.937..0.939 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 48kB
        Buffers: shared hit=12
        ->  Seq Scan on documents  (cost=0.00..15.50 rows=200 width=199) (actual time=0.009..0.865 rows=200 loops=1)
              Filter: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Buffers: shared hit=12
Planning:
  Buffers: shared hit=1
Planning Time: 0.061 ms
Execution Time: 0.953 ms
```

## Claim query EXPLAIN (ANALYZE, BUFFERS)

```
Limit  (cost=9.33..9.35 rows=10 width=168) (actual time=0.077..0.079 rows=10 loops=1)
  Buffers: shared hit=14
  CTE pending
    ->  Limit  (cost=4.71..4.84 rows=10 width=150) (actual time=0.054..0.059 rows=10 loops=1)
          Buffers: shared hit=12
          ->  LockRows  (cost=4.71..5.13 rows=33 width=150) (actual time=0.053..0.058 rows=10 loops=1)
                Buffers: shared hit=12
                ->  Sort  (cost=4.71..4.80 rows=33 width=150) (actual time=0.048..0.049 rows=10 loops=1)
                      Sort Key: triage_jobs.available_at, triage_jobs.created_at
                      Sort Method: quicksort  Memory: 35kB
                      Buffers: shared hit=2
                      ->  Seq Scan on triage_jobs  (cost=0.00..4.00 rows=33 width=150) (actual time=0.004..0.020 rows=100 loops=1)
                            Filter: ((status = ANY ('{pending,failed}'::text[])) AND (retry_count < max_retries) AND (available_at <= now()))
                            Buffers: shared hit=2
  CTE stale
    ->  Limit  (cost=4.01..4.02 rows=1 width=150) (actual time=0.008..0.008 rows=0 loops=1)
          Buffers: shared hit=2
          ->  LockRows  (cost=4.01..4.02 rows=1 width=150) (actual time=0.008..0.008 rows=0 loops=1)
                Buffers: shared hit=2
                ->  Sort  (cost=4.01..4.01 rows=1 width=150) (actual time=0.007..0.007 rows=0 loops=1)
                      Sort Key: triage_jobs_1.available_at, triage_jobs_1.created_at
                      Sort Method: quicksort  Memory: 25kB
                      Buffers: shared hit=2
                      ->  Seq Scan on triage_jobs triage_jobs_1  (cost=0.00..4.00 rows=1 width=150) (actual time=0.006..0.006 rows=0 loops=1)
                            Filter: ((claimed_at IS NOT NULL) AND (status = 'in_progress'::text) AND (claimed_at <= (now() - '00:05:00'::interval)))
                            Rows Removed by Filter: 100
                            Buffers: shared hit=2
  ->  Sort  (cost=0.47..0.49 rows=11 width=168) (actual time=0.076..0.077 rows=10 loops=1)
        Sort Key: pending.available_at, pending.created_at
        Sort Method: quicksort  Memory: 26kB
        Buffers: shared hit=14
        ->  Append  (cost=0.00..0.28 rows=11 width=168) (actual time=0.056..0.072 rows=10 loops=1)
              Buffers: shared hit=14
              ->  CTE Scan on pending  (cost=0.00..0.20 rows=10 width=168) (actual time=0.055..0.062 rows=10 loops=1)
                    Buffers: shared hit=12
              ->  CTE Scan on stale  (cost=0.00..0.02 rows=1 width=168) (actual time=0.008..0.008 rows=0 loops=1)
                    Buffers: shared hit=2
Planning:
  Buffers: shared hit=39
Planning Time: 0.182 ms
Execution Time: 0.103 ms
```

## Seqscan-disabled plans

SET LOCAL enable_seqscan = off

### Hybrid search

### historical_issues vector

```
Limit  (cost=260.48..272.03 rows=50 width=198) (actual time=0.256..0.468 rows=40 loops=1)
  Buffers: shared hit=512
  ->  Index Scan using historical_issues_embedding_hnsw on historical_issues  (cost=260.48..375.98 rows=500 width=198) (actual time=0.255..0.462 rows=40 loops=1)
        Order By: (embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector)
        Buffers: shared hit=512
Planning:
  Buffers: shared hit=1
Planning Time: 0.027 ms
Execution Time: 0.480 ms
```

### historical_issues text

```
Limit  (cost=123.18..123.31 rows=50 width=190) (actual time=2.411..2.417 rows=50 loops=1)
  Buffers: shared hit=43
  ->  Sort  (cost=123.18..124.43 rows=500 width=190) (actual time=2.411..2.413 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 47kB
        Buffers: shared hit=43
        ->  Bitmap Heap Scan on historical_issues  (cost=70.82..106.57 rows=500 width=190) (actual time=0.104..2.246 rows=500 loops=1)
              Recheck Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Heap Blocks: exact=27
              Buffers: shared hit=43
              ->  Bitmap Index Scan on historical_issues_tsv_gin  (cost=0.00..70.70 rows=500 width=0) (actual time=0.092..0.092 rows=500 loops=1)
                    Index Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
                    Buffers: shared hit=16
Planning:
  Buffers: shared hit=1
Planning Time: 0.081 ms
Execution Time: 2.433 ms
```

### documents vector

```
Limit  (cost=196.36..209.11 rows=50 width=207) (actual time=0.176..0.375 rows=40 loops=1)
  Buffers: shared hit=552
  ->  Index Scan using documents_embedding_hnsw on documents  (cost=196.36..247.36 rows=200 width=207) (actual time=0.176..0.369 rows=40 loops=1)
        Order By: (embedding <=> '[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,-0.70710677,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]'::vector)
        Buffers: shared hit=552
Planning:
  Buffers: shared hit=1
Planning Time: 0.024 ms
Execution Time: 0.385 ms
```

### documents text

```
Limit  (cost=61.66..61.79 rows=50 width=199) (actual time=0.983..0.989 rows=50 loops=1)
  Buffers: shared hit=21
  ->  Sort  (cost=61.66..62.16 rows=200 width=199) (actual time=0.982..0.985 rows=50 loops=1)
        Sort Key: (ts_rank_cd(tsv, '''calibr'' & ''procedur'''::tsquery)) DESC, id
        Sort Method: top-N heapsort  Memory: 48kB
        Buffers: shared hit=21
        ->  Bitmap Heap Scan on documents  (cost=39.52..55.02 rows=200 width=199) (actual time=0.047..0.911 rows=200 loops=1)
              Recheck Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
              Heap Blocks: exact=12
              Buffers: shared hit=21
              ->  Bitmap Index Scan on documents_tsv_gin  (cost=0.00..39.47 rows=200 width=0) (actual time=0.037..0.037 rows=200 loops=1)
                    Index Cond: (tsv @@ '''calibr'' & ''procedur'''::tsquery)
                    Buffers: shared hit=9
Planning:
  Buffers: shared hit=1
Planning Time: 0.065 ms
Execution Time: 1.003 ms
```

### Claim query

```
Limit  (cost=10000000009.75..10000000009.78 rows=10 width=168) (actual time=162.054..162.057 rows=10 loops=1)
  Buffers: shared hit=14
  CTE pending
    ->  Limit  (cost=0.14..5.26 rows=10 width=150) (actual time=0.029..0.053 rows=10 loops=1)
          Buffers: shared hit=12
          ->  LockRows  (cost=0.14..17.04 rows=33 width=150) (actual time=0.024..0.031 rows=10 loops=1)
                Buffers: shared hit=12
                ->  Index Scan using triage_jobs_claim_idx on triage_jobs  (cost=0.14..16.71 rows=33 width=150) (actual time=0.017..0.019 rows=10 loops=1)
                      Index Cond: (available_at <= now())
                      Filter: ((status = ANY ('{pending,failed}'::text[])) AND (retry_count < max_retries))
                      Buffers: shared hit=2
  CTE stale
    ->  Limit  (cost=10000000004.01..10000000004.02 rows=1 width=150) (actual time=0.016..0.017 rows=0 loops=1)
          Buffers: shared hit=2
          ->  LockRows  (cost=10000000004.01..10000000004.02 rows=1 width=150) (actual time=0.013..0.013 rows=0 loops=1)
                Buffers: shared hit=2
                ->  Sort  (cost=10000000004.01..10000000004.01 rows=1 width=150) (actual time=0.012..0.012 rows=0 loops=1)
                      Sort Key: triage_jobs_1.available_at, triage_jobs_1.created_at
                      Sort Method: quicksort  Memory: 25kB
                      Buffers: shared hit=2
                      ->  Seq Scan on triage_jobs triage_jobs_1  (cost=10000000000.00..10000000004.00 rows=1 width=150) (actual time=0.010..0.010 rows=0 loops=1)
                            Filter: ((claimed_at IS NOT NULL) AND (status = 'in_progress'::text) AND (claimed_at <= (now() - '00:05:00'::interval)))
                            Rows Removed by Filter: 100
                            Buffers: shared hit=2
  ->  Sort  (cost=0.47..0.49 rows=11 width=168) (actual time=0.099..0.100 rows=10 loops=1)
        Sort Key: pending.available_at, pending.created_at
        Sort Method: quicksort  Memory: 26kB
        Buffers: shared hit=14
        ->  Append  (cost=0.00..0.28 rows=11 width=168) (actual time=0.038..0.084 rows=10 loops=1)
              Buffers: shared hit=14
              ->  CTE Scan on pending  (cost=0.00..0.20 rows=10 width=168) (actual time=0.037..0.064 rows=10 loops=1)
                    Buffers: shared hit=12
              ->  CTE Scan on stale  (cost=0.00..0.02 rows=1 width=168) (actual time=0.017..0.017 rows=0 loops=1)
                    Buffers: shared hit=2
Planning Time: 0.121 ms
JIT:
  Functions: 18
  Options: Inlining true, Optimization true, Expressions true, Deforming true
  Timing: Generation 0.828 ms, Inlining 47.992 ms, Optimization 69.074 ms, Emission 44.895 ms, Total 162.789 ms
Execution Time: 175.028 ms
```
