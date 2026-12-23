# Phase 1 EXPLAIN (ANALYZE, BUFFERS)

## Environment

- PostgreSQL: 16.16 (Debian 16.16-1.pgdg13+1)
- pgvector: 1.0.0
- seed: 42
- historical_issues: 500 (requested 500)
- documents: 200 (requested 200)
- triage_jobs: 100 (requested 100)

## Hybrid search (planner defaults)

```
EXPLAIN (ANALYZE, BUFFERS)
Limit  (cost=145.24..145.26 rows=10 width=172) (actual time=11.879..11.884 rows=10 loops=1)
  Buffers: shared hit=3427
  ->  Sort  (cost=145.24..145.36 rows=50 width=172) (actual time=11.878..11.882 rows=10 loops=1)
        Sort Key: ((COALESCE((1.0 / (('60'::smallint + (row_number() OVER (?))))::numeric), '0'::numeric) + COALESCE((1.0 / (('60'::smallint + t.text_rank))::numeric), '0'::numeric))) DESC, (COALESCE(nearest.id, t.id))
        Sort Method: top-N heapsort  Memory: 30kB
        Buffers: shared hit=3427
        ->  Hash Full Join  (cost=138.37..144.16 rows=50 width=172) (actual time=11.805..11.854 rows=51 loops=1)
              Hash Cond: (nearest.id = t.id)
              Buffers: shared hit=3424
              ->  WindowAgg  (cost=66.13..69.86 rows=50 width=289) (actual time=2.775..2.789 rows=50 loops=1)
                    Buffers: shared hit=3379
                    ->  Incremental Sort  (cost=66.13..68.98 rows=50 width=281) (actual time=2.773..2.776 rows=50 loops=1)
                          Sort Key: nearest.cosine_distance, nearest.id
                          Presorted Key: nearest.cosine_distance
                          Full-sort Groups: 1  Sort Method: quicksort  Average Memory: 40kB  Peak Memory: 40kB
                          Buffers: shared hit=3379
                          ->  Subquery Scan on nearest  (cost=66.11..66.73 rows=50 width=281) (actual time=2.737..2.751 rows=50 loops=1)
                                Buffers: shared hit=3376
                                ->  Limit  (cost=66.11..66.23 rows=50 width=289) (actual time=2.731..2.737 rows=50 loops=1)
                                      Buffers: shared hit=3376
                                      ->  Sort  (cost=66.11..67.36 rows=500 width=289) (actual time=2.730..2.732 rows=50 loops=1)
                                            Sort Key: ((historical_issues.embedding <=> '[query-embedding]'::vector))
                                            Sort Method: top-N heapsort  Memory: 61kB
                                            Buffers: shared hit=3376
                                            ->  Seq Scan on historical_issues  (cost=0.00..49.50 rows=500 width=289) (actual time=0.016..2.575 rows=500 loops=1)
                                                  Buffers: shared hit=3376
              ->  Hash  (cost=71.61..71.61 rows=50 width=285) (actual time=9.021..9.023 rows=50 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 24kB
                    Buffers: shared hit=45
                    ->  Subquery Scan on t  (cost=67.38..71.61 rows=50 width=285) (actual time=8.990..9.009 rows=50 loops=1)
                          Buffers: shared hit=45
                          ->  WindowAgg  (cost=67.38..71.11 rows=50 width=285) (actual time=8.989..9.003 rows=50 loops=1)
                                Buffers: shared hit=45
                                ->  Incremental Sort  (cost=67.38..70.23 rows=50 width=277) (actual time=8.986..8.989 rows=50 loops=1)
                                      Sort Key: matches.ts_rank DESC, matches.id
                                      Presorted Key: matches.ts_rank
                                      Full-sort Groups: 1  Sort Method: quicksort  Average Memory: 39kB  Peak Memory: 39kB
                                      Buffers: shared hit=45
                                      ->  Subquery Scan on matches  (cost=67.36..67.98 rows=50 width=277) (actual time=8.948..8.960 rows=50 loops=1)
                                            Buffers: shared hit=42
                                            ->  Limit  (cost=67.36..67.48 rows=50 width=281) (actual time=8.947..8.953 rows=50 loops=1)
                                                  Buffers: shared hit=42
                                                  ->  Sort  (cost=67.36..68.61 rows=500 width=281) (actual time=8.947..8.949 rows=50 loops=1)
                                                        Sort Key: (ts_rank_cd(historical_issues_1.tsv, '''json'' & ''schema'' & ''generat'' & ''valid'' & ''perform'''::tsquery)) DESC
                                                        Sort Method: top-N heapsort  Memory: 61kB
                                                        Buffers: shared hit=42
                                                        ->  Seq Scan on historical_issues historical_issues_1  (cost=0.00..50.75 rows=500 width=281) (actual time=0.072..8.802 rows=500 loops=1)
                                                              Filter: (tsv @@ '''json'' & ''schema'' & ''generat'' & ''valid'' & ''perform'''::tsquery)
                                                              Buffers: shared hit=42
Planning:
  Buffers: shared hit=65
Planning Time: 0.278 ms
Execution Time: 11.948 ms
```

## Hybrid search (enable_seqscan = off)

```
EXPLAIN (ANALYZE, BUFFERS)
Limit  (cost=1728.40..1728.43 rows=10 width=172) (actual time=9.716..9.720 rows=10 loops=1)
  Buffers: shared hit=665
  ->  Sort  (cost=1728.40..1728.53 rows=50 width=172) (actual time=9.715..9.719 rows=10 loops=1)
        Sort Key: ((COALESCE((1.0 / (('60'::smallint + (row_number() OVER (?))))::numeric), '0'::numeric) + COALESCE((1.0 / (('60'::smallint + t.text_rank))::numeric), '0'::numeric))) DESC, (COALESCE(nearest.id, t.id))
        Sort Method: top-N heapsort  Memory: 30kB
        Buffers: shared hit=665
        ->  Hash Full Join  (cost=1652.93..1727.32 rows=50 width=172) (actual time=9.634..9.692 rows=58 loops=1)
              Hash Cond: (nearest.id = t.id)
              Buffers: shared hit=665
              ->  WindowAgg  (cost=1475.38..1547.71 rows=50 width=289) (actual time=0.534..0.547 rows=50 loops=1)
                    Buffers: shared hit=599
                    ->  Incremental Sort  (cost=1475.38..1546.84 rows=50 width=281) (actual time=0.533..0.536 rows=50 loops=1)
                          Sort Key: nearest.cosine_distance, nearest.id
                          Presorted Key: nearest.cosine_distance
                          Full-sort Groups: 1  Sort Method: quicksort  Average Memory: 40kB  Peak Memory: 40kB
                          Buffers: shared hit=599
                          ->  Subquery Scan on nearest  (cost=1473.96..1544.59 rows=50 width=281) (actual time=0.157..0.511 rows=50 loops=1)
                                Buffers: shared hit=599
                                ->  Limit  (cost=1473.96..1544.09 rows=50 width=289) (actual time=0.157..0.504 rows=50 loops=1)
                                      Buffers: shared hit=599
                                      ->  Index Scan using historical_issues_embedding_hnsw on historical_issues  (cost=1473.96..2175.25 rows=500 width=289) (actual time=0.156..0.498 rows=50 loops=1)
                                            Order By: (embedding <=> '[query-embedding]'::vector)
                                            Buffers: shared hit=599
              ->  Hash  (cost=176.92..176.92 rows=50 width=285) (actual time=9.094..9.095 rows=50 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 24kB
                    Buffers: shared hit=66
                    ->  Subquery Scan on t  (cost=172.69..176.92 rows=50 width=285) (actual time=9.063..9.082 rows=50 loops=1)
                          Buffers: shared hit=66
                          ->  WindowAgg  (cost=172.69..176.42 rows=50 width=285) (actual time=9.062..9.076 rows=50 loops=1)
                                Buffers: shared hit=66
                                ->  Incremental Sort  (cost=172.69..175.55 rows=50 width=277) (actual time=9.059..9.063 rows=50 loops=1)
                                      Sort Key: matches.ts_rank DESC, matches.id
                                      Presorted Key: matches.ts_rank
                                      Full-sort Groups: 1  Sort Method: quicksort  Average Memory: 39kB  Peak Memory: 39kB
                                      Buffers: shared hit=66
                                      ->  Subquery Scan on matches  (cost=172.67..173.30 rows=50 width=277) (actual time=9.025..9.038 rows=50 loops=1)
                                            Buffers: shared hit=66
                                            ->  Limit  (cost=172.67..172.80 rows=50 width=281) (actual time=9.024..9.031 rows=50 loops=1)
                                                  Buffers: shared hit=66
                                                  ->  Sort  (cost=172.67..173.92 rows=500 width=281) (actual time=9.024..9.027 rows=50 loops=1)
                                                        Sort Key: (ts_rank_cd(historical_issues_1.tsv, '''json'' & ''schema'' & ''generat'' & ''valid'' & ''perform'''::tsquery)) DESC
                                                        Sort Method: top-N heapsort  Memory: 61kB
                                                        Buffers: shared hit=66
                                                        ->  Bitmap Heap Scan on historical_issues historical_issues_1  (cost=105.31..156.06 rows=500 width=281) (actual time=0.310..8.871 rows=500 loops=1)
                                                              Recheck Cond: (tsv @@ '''json'' & ''schema'' & ''generat'' & ''valid'' & ''perform'''::tsquery)
                                                              Heap Blocks: exact=42
                                                              Buffers: shared hit=66
                                                              ->  Bitmap Index Scan on historical_issues_tsv_gin  (cost=0.00..105.19 rows=500 width=0) (actual time=0.256..0.256 rows=500 loops=1)
                                                                    Index Cond: (tsv @@ '''json'' & ''schema'' & ''generat'' & ''valid'' & ''perform'''::tsquery)
                                                                    Buffers: shared hit=24
Planning:
  Buffers: shared hit=2
Planning Time: 0.217 ms
Execution Time: 9.763 ms
```

## SKIP LOCKED claim (planner defaults)

```
EXPLAIN (ANALYZE, BUFFERS)
SELECT ... FOR UPDATE SKIP LOCKED
Limit  (cost=4.71..4.84 rows=10 width=38) (actual time=0.042..0.048 rows=10 loops=1)
  Buffers: shared hit=12
  ->  LockRows  (cost=4.71..5.13 rows=33 width=38) (actual time=0.042..0.046 rows=10 loops=1)
        Buffers: shared hit=12
        ->  Sort  (cost=4.71..4.80 rows=33 width=38) (actual time=0.037..0.038 rows=10 loops=1)
              Sort Key: available_at, created_at
              Sort Method: quicksort  Memory: 31kB
              Buffers: shared hit=2
              ->  Seq Scan on triage_jobs  (cost=0.00..4.00 rows=33 width=38) (actual time=0.005..0.022 rows=100 loops=1)
                    Filter: ((status = ANY ('{pending,failed}'::text[])) AND (retry_count < max_retries) AND (available_at <= now()))
                    Buffers: shared hit=2
Planning:
  Buffers: shared hit=35
Planning Time: 0.105 ms
Execution Time: 0.059 ms
```

## SKIP LOCKED claim (enable_seqscan = off)

```
EXPLAIN (ANALYZE, BUFFERS)
SELECT ... FOR UPDATE SKIP LOCKED
Limit  (cost=0.14..5.26 rows=10 width=38) (actual time=0.013..0.020 rows=10 loops=1)
  Buffers: shared hit=12
  ->  LockRows  (cost=0.14..17.04 rows=33 width=38) (actual time=0.012..0.019 rows=10 loops=1)
        Buffers: shared hit=12
        ->  Index Scan using triage_jobs_claim_idx on triage_jobs  (cost=0.14..16.71 rows=33 width=38) (actual time=0.008..0.011 rows=10 loops=1)
              Index Cond: (available_at <= now())
              Filter: ((status = ANY ('{pending,failed}'::text[])) AND (retry_count < max_retries))
              Buffers: shared hit=2
Planning Time: 0.056 ms
Execution Time: 0.030 ms
```
