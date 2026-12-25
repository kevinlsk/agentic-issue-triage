from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from psycopg import Connection
from psycopg.errors import UniqueViolation

from fixtures_m4 import (
    connect_queue,
    count_jobs,
    count_tickets,
    count_tickets_for_key,
    db_now,
    fetch_job,
    fetch_job_by_ticket,
    fetch_ticket,
    insert_ticket_and_job,
    job_snapshot,
)
from fixtures_m4 import queue_conn as queue_conn
from issue_triage.queue import (
    QueueError,
    claim_jobs,
    complete_job,
    fail_job,
    submit_ticket,
)

pytestmark = pytest.mark.usefixtures("queue_conn")


def test_sequential_duplicate_idempotency_key_returns_the_same_ticket_and_a_single_job(
    queue_conn: Connection,
) -> None:
    first = submit_ticket(
        queue_conn,
        idempotency_key="same-key",
        title="Crash on schema",
        body="repro",
        metadata={"source": "ui"},
    )
    queue_conn.commit()
    second = submit_ticket(
        queue_conn,
        idempotency_key="same-key",
        title="Crash on schema",
        body="repro",
        metadata={"source": "ui"},
    )
    queue_conn.commit()
    assert first.ticket.id == second.ticket.id
    assert first.outcome == "created"
    assert second.outcome == "replayed"
    assert count_tickets_for_key(queue_conn, "same-key") == 1
    assert count_jobs(queue_conn) == 1
    job = fetch_job_by_ticket(queue_conn, first.ticket.id)
    now = db_now(queue_conn)
    assert job["status"] == "pending"
    assert job["retry_count"] == 0
    assert job["max_retries"] == 3
    assert job["available_at"] <= now


def test_concurrent_duplicate_idempotency_key_race_returns_one_ticket_and_one_job(
    migrated_database: str,
    queue_conn: Connection,
) -> None:
    barrier = threading.Barrier(2)
    outcomes: list[Any] = []
    errors: list[BaseException] = []

    def submit_once() -> None:
        conn = connect_queue(migrated_database)
        try:
            barrier.wait(timeout=10)
            result = submit_ticket(
                conn,
                idempotency_key="race-key",
                title="Same title",
                body="Same body",
                metadata={"k": "v"},
            )
            conn.commit()
            outcomes.append(result)
        except BaseException as exc:
            errors.append(exc)
            conn.rollback()
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit_once) for _ in range(2)]
        for future in futures:
            future.result(timeout=15)

    assert errors == []
    assert not any(isinstance(error, UniqueViolation) for error in errors)
    assert len(outcomes) == 2
    assert outcomes[0].ticket.id == outcomes[1].ticket.id
    assert {result.outcome for result in outcomes} <= {"created", "replayed"}
    assert "conflict" not in {result.outcome for result in outcomes}
    queue_conn.commit()
    assert count_tickets_for_key(queue_conn, "race-key") == 1
    assert count_jobs(queue_conn) == 1


def test_distinct_idempotency_keys_create_distinct_tickets_and_jobs(
    queue_conn: Connection,
) -> None:
    first = submit_ticket(
        queue_conn,
        idempotency_key="a",
        title="Title A",
        body="Body A",
    )
    second = submit_ticket(
        queue_conn,
        idempotency_key="b",
        title="Title B",
        body="Body B",
    )
    queue_conn.commit()
    assert first.outcome == "created"
    assert second.outcome == "created"
    assert first.ticket.id != second.ticket.id
    assert first.job.id != second.job.id
    assert first.job.ticket_id == first.ticket.id
    assert second.job.ticket_id == second.ticket.id
    assert count_tickets(queue_conn) == 2
    assert count_jobs(queue_conn) == 2


@pytest.mark.parametrize(
    ("title", "body", "metadata"),
    [
        ("B", "x", {}),
        ("A", "different-body", {}),
        ("A", "x", {"changed": True}),
    ],
)
def test_conflicting_payload_on_an_existing_idempotency_key_is_outcome_conflict(
    queue_conn: Connection,
    title: str,
    body: str,
    metadata: dict[str, Any],
) -> None:
    created = submit_ticket(
        queue_conn,
        idempotency_key="k1",
        title="A",
        body="x",
        metadata={},
    )
    queue_conn.commit()
    conflicted = submit_ticket(
        queue_conn,
        idempotency_key="k1",
        title=title,
        body=body,
        metadata=metadata,
    )
    queue_conn.commit()
    assert conflicted.outcome == "conflict"
    assert conflicted.ticket.id == created.ticket.id
    assert conflicted.job.id == created.job.id
    assert conflicted.ticket.title == "A"
    stored = fetch_ticket(queue_conn, created.ticket.id)
    assert stored["title"] == "A"
    assert stored["body"] == "x"
    assert stored["metadata"] == {}
    assert count_tickets(queue_conn) == 1
    assert count_jobs(queue_conn) == 1


def test_metadata_none_is_stored_as_an_empty_object(queue_conn: Connection) -> None:
    created = submit_ticket(
        queue_conn,
        idempotency_key="meta-none",
        title="Title",
        body="Body",
        metadata=None,
    )
    queue_conn.commit()
    stored = fetch_ticket(queue_conn, created.ticket.id)
    assert stored["metadata"] == {}
    replayed = submit_ticket(
        queue_conn,
        idempotency_key="meta-none",
        title="Title",
        body="Body",
        metadata={},
    )
    queue_conn.commit()
    assert replayed.outcome == "replayed"
    assert replayed.ticket.id == created.ticket.id


def test_concurrent_multi_connection_claim_jobs_never_duplicates_a_claim(
    migrated_database: str,
    queue_conn: Connection,
) -> None:
    job_ids = []
    for index in range(8):
        _, job_id = insert_ticket_and_job(queue_conn, idempotency_key=f"claim-{index}")
        job_ids.append(job_id)
    queue_conn.commit()
    start = threading.Barrier(4)
    hold = threading.Barrier(4)
    claimed_by_worker: dict[str, list[Any]] = {}
    errors: list[BaseException] = []

    def claim_once(worker_id: str) -> None:
        conn = connect_queue(migrated_database)
        try:
            start.wait(timeout=10)
            claimed = claim_jobs(conn, worker_id=worker_id, batch_size=2)
            hold.wait(timeout=10)
            conn.commit()
            claimed_by_worker[worker_id] = claimed
        except BaseException as exc:
            errors.append(exc)
            conn.rollback()
        finally:
            conn.close()

    worker_ids = ["w1", "w2", "w3", "w4"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(claim_once, worker_id) for worker_id in worker_ids]
        for future in futures:
            future.result(timeout=20)

    assert errors == []
    returned_ids = [job.id for claimed in claimed_by_worker.values() for job in claimed]
    assert len(returned_ids) == len(set(returned_ids))
    assert set(returned_ids) == set(job_ids)
    queue_conn.commit()
    for worker_id, claimed in claimed_by_worker.items():
        for job in claimed:
            row = fetch_job(queue_conn, job.id)
            assert row["status"] == "in_progress"
            assert row["claimed_by"] == worker_id
            assert row["claimed_at"] is not None


def test_concurrent_claims_across_mixed_pending_and_stale_in_progress_jobs_do_not_over_lock(
    migrated_database: str,
    queue_conn: Connection,
) -> None:
    pending_ids = []
    for index in range(2):
        _, job_id = insert_ticket_and_job(
            queue_conn,
            idempotency_key=f"mixed-pending-{index}",
            status="pending",
        )
        pending_ids.append(job_id)
    stale_ids = []
    for index in range(2):
        _, job_id = insert_ticket_and_job(
            queue_conn,
            idempotency_key=f"mixed-stale-{index}",
            status="in_progress",
            retry_count=0,
            max_retries=3,
            claimed_at_sql="now() - interval '301 seconds'",
            claimed_by="crasher",
        )
        stale_ids.append(job_id)
    queue_conn.commit()
    claimable_ids = set(pending_ids) | set(stale_ids)
    start = threading.Barrier(2)
    hold = threading.Barrier(2)
    claimed_by_worker: dict[str, list[Any]] = {}
    errors: list[BaseException] = []

    def claim_once(worker_id: str) -> None:
        conn = connect_queue(migrated_database)
        try:
            start.wait(timeout=10)
            claimed = claim_jobs(
                conn,
                worker_id=worker_id,
                batch_size=2,
                claim_timeout_seconds=300,
            )
            hold.wait(timeout=10)
            conn.commit()
            claimed_by_worker[worker_id] = claimed
        except BaseException as exc:
            errors.append(exc)
            conn.rollback()
        finally:
            conn.close()

    worker_ids = ["mixed-a", "mixed-b"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim_once, worker_id) for worker_id in worker_ids]
        for future in futures:
            future.result(timeout=20)

    assert errors == []
    assert set(claimed_by_worker) == set(worker_ids)
    first_ids = {job.id for job in claimed_by_worker["mixed-a"]}
    second_ids = {job.id for job in claimed_by_worker["mixed-b"]}
    assert len(claimed_by_worker["mixed-a"]) == 2
    assert len(claimed_by_worker["mixed-b"]) == 2
    assert first_ids.isdisjoint(second_ids)
    assert first_ids | second_ids == claimable_ids
    queue_conn.commit()
    for worker_id, claimed in claimed_by_worker.items():
        for job in claimed:
            row = fetch_job(queue_conn, job.id)
            assert row["status"] == "in_progress"
            assert row["claimed_by"] == worker_id
            assert row["claimed_at"] is not None


def test_claim_jobs_respects_batch_size(queue_conn: Connection) -> None:
    for index in range(5):
        insert_ticket_and_job(queue_conn, idempotency_key=f"batch-{index}")
    queue_conn.commit()
    claimed = claim_jobs(queue_conn, worker_id="batcher", batch_size=2)
    queue_conn.commit()
    assert len(claimed) == 2
    remaining = claim_jobs(queue_conn, worker_id="next", batch_size=10)
    queue_conn.commit()
    assert len(remaining) == 3


def test_an_empty_queue_returns_an_empty_list(queue_conn: Connection) -> None:
    _, completed_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="done",
        status="completed",
    )
    queue_conn.commit()
    before = job_snapshot(queue_conn, completed_id)
    claimed = claim_jobs(queue_conn, worker_id="idle", batch_size=5)
    queue_conn.commit()
    assert claimed == []
    assert job_snapshot(queue_conn, completed_id) == before


def test_completed_dead_letter_fresh_in_progress_and_future_available_jobs_are_skipped(
    queue_conn: Connection,
) -> None:
    _, completed_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="skip-completed",
        status="completed",
    )
    _, dead_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="skip-dead",
        status="dead_letter",
        retry_count=3,
    )
    _, fresh_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="skip-fresh",
        status="in_progress",
        claimed_at_sql="now() - interval '10 seconds'",
        claimed_by="owner",
    )
    _, future_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="skip-future",
        status="pending",
        available_at_sql="now() + interval '1 hour'",
    )
    _, ready_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="skip-ready",
        status="pending",
        available_at_sql="now() - interval '1 minute'",
    )
    queue_conn.commit()
    originals = {
        completed_id: fetch_job(queue_conn, completed_id)["status"],
        dead_id: fetch_job(queue_conn, dead_id)["status"],
        fresh_id: fetch_job(queue_conn, fresh_id)["status"],
        future_id: fetch_job(queue_conn, future_id)["status"],
    }
    claimed = claim_jobs(
        queue_conn,
        worker_id="skipper",
        batch_size=10,
        claim_timeout_seconds=300,
    )
    queue_conn.commit()
    assert [job.id for job in claimed] == [ready_id]
    for job_id, status in originals.items():
        assert fetch_job(queue_conn, job_id)["status"] == status


def test_a_stale_in_progress_job_is_reclaimable_after_claim_timeout_seconds(
    queue_conn: Connection,
) -> None:
    _, stale_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="stale",
        status="in_progress",
        retry_count=0,
        max_retries=3,
        claimed_at_sql="now() - interval '301 seconds'",
        claimed_by="a",
    )
    _, fresh_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="fresh",
        status="in_progress",
        retry_count=0,
        max_retries=3,
        claimed_at_sql="now() - interval '10 seconds'",
        claimed_by="a",
    )
    queue_conn.commit()
    before = db_now(queue_conn)
    claimed = claim_jobs(
        queue_conn,
        worker_id="b",
        batch_size=10,
        claim_timeout_seconds=300,
    )
    queue_conn.commit()
    assert [job.id for job in claimed] == [stale_id]
    stale = fetch_job(queue_conn, stale_id)
    assert stale["claimed_by"] == "b"
    assert stale["claimed_at"] >= before
    assert stale["retry_count"] == 1
    assert stale["status"] == "in_progress"
    fresh = fetch_job(queue_conn, fresh_id)
    assert fresh["claimed_by"] == "a"
    assert fresh["retry_count"] == 0
    assert fresh_id not in {job.id for job in claimed}


def test_a_stale_in_progress_job_at_max_retries_is_dead_lettered_instead_of_reclaimed(
    queue_conn: Connection,
) -> None:
    _, job_id = insert_ticket_and_job(
        queue_conn,
        idempotency_key="stale-max",
        status="in_progress",
        retry_count=3,
        max_retries=3,
        claimed_at_sql="now() - interval '301 seconds'",
        claimed_by="crasher",
    )
    queue_conn.commit()
    claimed = claim_jobs(
        queue_conn,
        worker_id="reaper",
        batch_size=10,
        claim_timeout_seconds=300,
    )
    queue_conn.commit()
    assert claimed == []
    row = fetch_job(queue_conn, job_id)
    assert row["status"] == "dead_letter"
    assert row["retry_count"] == 3
    again = claim_jobs(queue_conn, worker_id="reaper", batch_size=10)
    queue_conn.commit()
    assert again == []
    assert fetch_job(queue_conn, job_id)["status"] == "dead_letter"


def test_complete_job_and_fail_job_reject_a_stale_worker_id_after_reclaim(
    queue_conn: Connection,
) -> None:
    submitted = submit_ticket(
        queue_conn,
        idempotency_key="stale-owner",
        title="Title",
        body="Body",
    )
    queue_conn.commit()
    claimed_a = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in claimed_a] == [submitted.job.id]
    queue_conn.execute(
        "UPDATE triage_jobs SET claimed_at = now() - interval '301 seconds' WHERE id = %s",
        (submitted.job.id,),
    )
    queue_conn.commit()
    claimed_b = claim_jobs(
        queue_conn,
        worker_id="b",
        batch_size=1,
        claim_timeout_seconds=300,
    )
    queue_conn.commit()
    assert [job.id for job in claimed_b] == [submitted.job.id]
    before = job_snapshot(queue_conn, submitted.job.id)
    with pytest.raises(QueueError):
        complete_job(queue_conn, submitted.job.id, "a")
    queue_conn.rollback()
    with pytest.raises(QueueError):
        fail_job(queue_conn, submitted.job.id, "a", "late", backoff_seconds=5)
    queue_conn.rollback()
    after = job_snapshot(queue_conn, submitted.job.id)
    assert after["status"] == "in_progress"
    assert after["claimed_by"] == "b"
    assert after["retry_count"] == before["retry_count"]
    assert after["last_error"] == before["last_error"]
    complete_job(queue_conn, submitted.job.id, "b")
    queue_conn.commit()
    assert fetch_job(queue_conn, submitted.job.id)["status"] == "completed"


def test_a_failed_job_with_a_future_backoff_is_unclaimable_until_available_at_elapses(
    queue_conn: Connection,
) -> None:
    submitted = submit_ticket(
        queue_conn,
        idempotency_key="backoff",
        title="Title",
        body="Body",
    )
    queue_conn.commit()
    claimed = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in claimed] == [submitted.job.id]
    fail_job(queue_conn, submitted.job.id, "a", "temporary", backoff_seconds=30)
    queue_conn.commit()
    row = fetch_job(queue_conn, submitted.job.id)
    now = db_now(queue_conn)
    assert row["status"] == "failed"
    assert row["retry_count"] == 1
    assert row["last_error"] == "temporary"
    delay = (row["available_at"] - now).total_seconds()
    assert 25 <= delay <= 35
    blocked = claim_jobs(queue_conn, worker_id="b", batch_size=1)
    queue_conn.commit()
    assert blocked == []
    queue_conn.execute(
        "UPDATE triage_jobs SET available_at = now() - interval '1 second' WHERE id = %s",
        (submitted.job.id,),
    )
    queue_conn.commit()
    ready = claim_jobs(queue_conn, worker_id="b", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in ready] == [submitted.job.id]


def test_zero_backoff_is_immediately_reclaimable(queue_conn: Connection) -> None:
    submitted = submit_ticket(
        queue_conn,
        idempotency_key="zero-backoff",
        title="Title",
        body="Body",
    )
    queue_conn.commit()
    claimed = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in claimed] == [submitted.job.id]
    fail_job(queue_conn, submitted.job.id, "a", "retry-now", backoff_seconds=0)
    queue_conn.commit()
    again = claim_jobs(queue_conn, worker_id="b", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in again] == [submitted.job.id]


def test_reaching_max_retries_transitions_the_job_to_dead_letter(
    queue_conn: Connection,
) -> None:
    submitted = submit_ticket(
        queue_conn,
        idempotency_key="max-retries",
        title="Title",
        body="Body",
    )
    queue_conn.commit()
    job_id = submitted.job.id
    for attempt in range(3):
        claimed = claim_jobs(queue_conn, worker_id="a", batch_size=1)
        queue_conn.commit()
        assert [job.id for job in claimed] == [job_id]
        fail_job(
            queue_conn,
            job_id,
            "a",
            f"fail-{attempt}",
            backoff_seconds=0,
        )
        queue_conn.commit()
    row = fetch_job(queue_conn, job_id)
    assert row["status"] == "dead_letter"
    assert row["retry_count"] == 3
    leftover = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert leftover == []


def test_complete_job_marks_completed_and_clears_last_error(queue_conn: Connection) -> None:
    submitted = submit_ticket(
        queue_conn,
        idempotency_key="complete-clears",
        title="Title",
        body="Body",
    )
    queue_conn.commit()
    claimed = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in claimed] == [submitted.job.id]
    fail_job(queue_conn, submitted.job.id, "a", "earlier", backoff_seconds=0)
    queue_conn.commit()
    reclaimed = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in reclaimed] == [submitted.job.id]
    before = fetch_job(queue_conn, submitted.job.id)
    assert before["last_error"] == "earlier"
    complete_job(queue_conn, submitted.job.id, "a")
    queue_conn.commit()
    after = fetch_job(queue_conn, submitted.job.id)
    assert after["status"] == "completed"
    assert after["last_error"] is None
    assert after["updated_at"] > before["updated_at"]
    leftover = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert leftover == []


@pytest.mark.parametrize("kind", ["missing", "completed", "dead_letter"])
def test_complete_job_on_a_missing_or_terminal_job_raises_a_domain_error(
    queue_conn: Connection,
    kind: str,
) -> None:
    if kind == "missing":
        job_id = uuid4()
        snapshots: dict[str, Any] = {}
    else:
        _, job_id = insert_ticket_and_job(
            queue_conn,
            idempotency_key=f"complete-{kind}",
            status=kind,
            retry_count=3 if kind == "dead_letter" else 0,
            last_error="prior" if kind == "dead_letter" else None,
        )
        queue_conn.commit()
        snapshots = job_snapshot(queue_conn, job_id)
    with pytest.raises(QueueError):
        complete_job(queue_conn, job_id, "anyone")
    queue_conn.rollback()
    if kind != "missing":
        after = job_snapshot(queue_conn, job_id)
        assert after["status"] == snapshots["status"]
        assert after["last_error"] == snapshots["last_error"]
        assert after["retry_count"] == snapshots["retry_count"]


@pytest.mark.parametrize("kind", ["missing", "completed", "dead_letter"])
def test_fail_job_on_a_missing_or_terminal_job_raises_a_domain_error(
    queue_conn: Connection,
    kind: str,
) -> None:
    if kind == "missing":
        job_id = uuid4()
        snapshots: dict[str, Any] = {}
    else:
        _, job_id = insert_ticket_and_job(
            queue_conn,
            idempotency_key=f"fail-{kind}",
            status=kind,
            retry_count=3 if kind == "dead_letter" else 0,
            last_error="prior" if kind == "dead_letter" else None,
        )
        queue_conn.commit()
        snapshots = job_snapshot(queue_conn, job_id)
    with pytest.raises(QueueError):
        fail_job(queue_conn, job_id, "anyone", "nope", backoff_seconds=30)
    queue_conn.rollback()
    if kind != "missing":
        after = job_snapshot(queue_conn, job_id)
        assert after["status"] == snapshots["status"]
        assert after["last_error"] == snapshots["last_error"]
        assert after["retry_count"] == snapshots["retry_count"]
        assert after["available_at"] == snapshots["available_at"]


def test_complete_job_and_fail_job_on_a_still_pending_unclaimed_job_raise_a_domain_error(
    queue_conn: Connection,
) -> None:
    submitted = submit_ticket(
        queue_conn,
        idempotency_key="pending-unclaimed",
        title="Title",
        body="Body",
    )
    queue_conn.commit()
    with pytest.raises(QueueError):
        complete_job(queue_conn, submitted.job.id, "a")
    queue_conn.rollback()
    with pytest.raises(QueueError):
        fail_job(queue_conn, submitted.job.id, "a", "nope", backoff_seconds=0)
    queue_conn.rollback()
    row = fetch_job(queue_conn, submitted.job.id)
    assert row["status"] == "pending"
    assert row["retry_count"] == 0


def test_a_second_complete_job_after_a_successful_complete_is_a_domain_error(
    queue_conn: Connection,
) -> None:
    submitted = submit_ticket(
        queue_conn,
        idempotency_key="double-complete",
        title="Title",
        body="Body",
    )
    queue_conn.commit()
    claimed = claim_jobs(queue_conn, worker_id="a", batch_size=1)
    queue_conn.commit()
    assert [job.id for job in claimed] == [submitted.job.id]
    complete_job(queue_conn, submitted.job.id, "a")
    queue_conn.commit()
    with pytest.raises(QueueError):
        complete_job(queue_conn, submitted.job.id, "a")
    queue_conn.rollback()
    assert count_jobs(queue_conn) == 1
    assert fetch_job(queue_conn, submitted.job.id)["status"] == "completed"


@pytest.mark.parametrize("batch_size", [0, -1])
def test_batch_size_less_than_1_is_rejected(
    queue_conn: Connection,
    batch_size: int,
) -> None:
    insert_ticket_and_job(queue_conn, idempotency_key=f"bad-batch-{batch_size}")
    queue_conn.commit()
    with pytest.raises(QueueError):
        claim_jobs(queue_conn, worker_id="a", batch_size=batch_size)
    queue_conn.rollback()
    row = queue_conn.execute("SELECT status, claimed_by FROM triage_jobs").fetchone()
    assert row is not None
    assert row[0] == "pending"
    assert row[1] is None


def test_jobs_are_claimed_in_available_at_then_created_at_order(
    queue_conn: Connection,
) -> None:
    _, job_b = insert_ticket_and_job(
        queue_conn,
        idempotency_key="order-b",
        available_at_sql="now() - interval '3 minutes'",
        created_at_sql="now() - interval '1 minute'",
    )
    _, job_a = insert_ticket_and_job(
        queue_conn,
        idempotency_key="order-a",
        available_at_sql="now() - interval '1 minute'",
        created_at_sql="now() - interval '2 minutes'",
    )
    _, job_c = insert_ticket_and_job(
        queue_conn,
        idempotency_key="order-c",
        available_at_sql="now() - interval '1 minute'",
        created_at_sql="now() - interval '30 seconds'",
    )
    queue_conn.commit()
    claimed = claim_jobs(queue_conn, worker_id="orderer", batch_size=2)
    queue_conn.commit()
    assert [job.id for job in claimed] == [job_b, job_a]
    leftover = fetch_job(queue_conn, job_c)
    assert leftover["status"] == "pending"


def test_locks_are_released_on_commit_so_a_later_claimer_on_the_same_pool_can_proceed(
    migrated_database: str,
    queue_conn: Connection,
) -> None:
    job_ids = []
    for index in range(3):
        _, job_id = insert_ticket_and_job(queue_conn, idempotency_key=f"lock-{index}")
        job_ids.append(job_id)
    queue_conn.commit()
    first = connect_queue(migrated_database)
    second = connect_queue(migrated_database)
    try:
        claimed_first = claim_jobs(first, worker_id="one", batch_size=2)
        first.commit()
        second.execute("SET LOCAL statement_timeout = '2s'")
        claimed_second = claim_jobs(second, worker_id="two", batch_size=2)
        second.commit()
    finally:
        first.close()
        second.close()
    first_ids = {job.id for job in claimed_first}
    second_ids = {job.id for job in claimed_second}
    assert first_ids.isdisjoint(second_ids)
    assert first_ids | second_ids == set(job_ids)
    queue_conn.commit()
    for job_id in first_ids:
        assert fetch_job(queue_conn, job_id)["claimed_by"] == "one"
    for job_id in second_ids:
        assert fetch_job(queue_conn, job_id)["claimed_by"] == "two"
