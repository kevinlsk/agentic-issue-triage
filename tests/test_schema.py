from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from psycopg import Connection
from psycopg.errors import CheckViolation

from issue_triage.tickets.persist import submit_ticket

EXPECTED_TABLES = {"documents", "historical_issues", "tickets", "triage_jobs"}


def _relation_names(conn: Connection) -> set[str]:
    rows = conn.execute(
        """
        SELECT relname
        FROM pg_class
        WHERE relkind = 'r'
          AND relnamespace = 'public'::regnamespace
        """
    ).fetchall()
    return {row[0] for row in rows}


def test_invalid_triage_category_raises_check_violation(conn: Connection) -> None:
    with pytest.raises(CheckViolation):
        conn.execute(
            """
            INSERT INTO historical_issues (
                github_issue_number, title, body, raw_labels, triage_category,
                embedding, metadata
            ) VALUES (
                1, 'bad category', '', '[]'::jsonb, 'not-a-taxonomy-value',
                %s, '{}'::jsonb
            )
            """,
            ([0.0] * 1023 + [1.0],),
        )
    conn.rollback()


def test_invalid_job_status_raises_check_violation(conn: Connection) -> None:
    ticket = submit_ticket(conn, idempotency_key="status-check", title="t", body="b")
    conn.commit()
    with pytest.raises(CheckViolation):
        conn.execute(
            "UPDATE triage_jobs SET status = %s WHERE ticket_id = %s",
            ("not-a-status", ticket.id),
        )
    conn.rollback()


def test_generated_tsv_weights_title_over_body(conn: Connection) -> None:
    conn.execute(
        """
        INSERT INTO historical_issues (
            github_issue_number, title, body, raw_labels, triage_category, embedding, metadata
        ) VALUES (
            1, 'alpha unique-title-token', 'beta unique-body-token', '[]'::jsonb, 'other',
            %s, '{}'::jsonb
        )
        """,
        ([0.0] * 1023 + [1.0],),
    )
    conn.commit()
    title_rank = conn.execute(
        """
        SELECT ts_rank_cd(tsv, plainto_tsquery('english', 'unique-title-token'))
        FROM historical_issues WHERE github_issue_number = 1
        """
    ).fetchone()
    body_rank = conn.execute(
        """
        SELECT ts_rank_cd(tsv, plainto_tsquery('english', 'unique-body-token'))
        FROM historical_issues WHERE github_issue_number = 1
        """
    ).fetchone()
    assert title_rank is not None and body_rank is not None
    assert title_rank[0] > body_rank[0]


def test_alembic_downgrade_and_upgrade_round_trip(alembic_cfg: Config, conn: Connection) -> None:
    command.downgrade(alembic_cfg, "base")
    remaining = _relation_names(conn)
    assert not EXPECTED_TABLES.intersection(remaining)
    command.upgrade(alembic_cfg, "head")
    assert EXPECTED_TABLES.issubset(_relation_names(conn))
