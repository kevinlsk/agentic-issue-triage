from __future__ import annotations

import threading
from datetime import timedelta

from psycopg import Connection

from issue_triage.queue.jobs import claim_jobs, complete_job, fail_job
from issue_triage.tickets.persist import submit_ticket


def test_ticket_submit_is_idempotent(conn: Connection) -> None:
    first = submit_ticket(conn, idempotency_key="k-1", title="Slow dump", body="model_dump is slow")
    second = submit_ticket(conn, idempotency_key="k-1", title="ignored", body="ignored")
    conn.commit()
    assert first.id == second.id
    ticket_count = conn.execute("SELECT count(*) FROM tickets").fetchone()
    job_count = conn.execute("SELECT count(*) FROM triage_jobs").fetchone()
    assert ticket_count == (1,)
    assert job_count == (1,)
    job = conn.execute(
        "SELECT status, retry_count, max_retries FROM triage_jobs WHERE ticket_id = %s",
        (first.id,),
    ).fetchone()
    assert job == ("pending", 0, 3)


def test_claim_skips_future_available_at(conn: Connection) -> None:
    ticket = submit_ticket(conn, idempotency_key="future", title="later", body="later")
    conn.execute(
        "UPDATE triage_jobs SET available_at = now() + interval '1 hour' WHERE ticket_id = %s",
        (ticket.id,),
    )
    conn.commit()
    claimed = claim_jobs(conn, worker_id="w1", batch_size=10)
    assert claimed == []


def test_complete_and_fail_lifecycle(conn: Connection) -> None:
    submit_ticket(conn, idempotency_key="done", title="done", body="done")
    conn.commit()
    [job] = claim_jobs(conn, worker_id="w1", batch_size=1)
    assert job.status == "in_progress"
    assert job.claimed_by == "w1"
    complete_job(conn, job.id)
    conn.commit()
    row = conn.execute(
        "SELECT status, last_error FROM triage_jobs WHERE id = %s",
        (job.id,),
    ).fetchone()
    assert row == ("completed", None)
    assert claim_jobs(conn, worker_id="w2", batch_size=10) == []

    retry = submit_ticket(conn, idempotency_key="retry", title="retry", body="retry")
    conn.commit()
    [open_job] = claim_jobs(conn, worker_id="w1", batch_size=1)
    fail_job(conn, open_job.id, error="boom", backoff=timedelta(seconds=0))
    conn.commit()
    failed = conn.execute(
        "SELECT status, retry_count, last_error, ticket_id FROM triage_jobs WHERE id = %s",
        (open_job.id,),
    ).fetchone()
    assert failed is not None
    assert failed[0] == "failed"
    assert failed[1] == 1
    assert failed[2] == "boom"
    assert failed[3] == retry.id
    [again] = claim_jobs(conn, worker_id="w2", batch_size=1)
    assert again.id == open_job.id
    fail_job(conn, again.id, error="boom2", backoff=timedelta(seconds=0))
    [third] = claim_jobs(conn, worker_id="w3", batch_size=1)
    fail_job(conn, third.id, error="boom3", backoff=timedelta(seconds=0))
    conn.commit()
    dead = conn.execute(
        "SELECT status, retry_count FROM triage_jobs WHERE id = %s",
        (open_job.id,),
    ).fetchone()
    assert dead == ("dead_letter", 3)
    assert claim_jobs(conn, worker_id="w4", batch_size=10) == []


def test_skip_locked_exclusive_claim_across_connections(conn: Connection, conn_factory) -> None:
    for index in range(20):
        submit_ticket(conn, idempotency_key=f"job-{index}", title=f"t{index}", body="body")
    conn.commit()
    claimed_ids: list = []
    lock = threading.Lock()
    errors: list[BaseException] = []

    def worker(worker_id: str) -> None:
        try:
            worker_conn = conn_factory()
            jobs = claim_jobs(worker_conn, worker_id=worker_id, batch_size=5)
            with lock:
                claimed_ids.extend(job.id for job in jobs)
        except BaseException as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker, args=(f"w{i}",)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len(claimed_ids) == 20
    assert len(set(claimed_ids)) == 20
    in_progress = conn.execute(
        "SELECT count(*) FROM triage_jobs WHERE status = 'in_progress'"
    ).fetchone()
    assert in_progress == (20,)
