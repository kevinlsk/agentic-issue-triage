from collections.abc import Sequence

from alembic import op

revision: str = "0002_m7_triage_results"
down_revision: str | None = "0001_m1_scaffold"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE triage_results (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
            category text NOT NULL,
            priority text NOT NULL,
            confidence double precision NOT NULL,
            citations jsonb NOT NULL DEFAULT '[]'::jsonb,
            drafted_reply text NOT NULL,
            escalated boolean NOT NULL,
            trace jsonb NOT NULL DEFAULT '[]'::jsonb,
            usage jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT triage_results_ticket_id_key UNIQUE (ticket_id),
            CONSTRAINT triage_results_category_check CHECK (
                category IN (
                    'bug',
                    'feature_request',
                    'documentation',
                    'json_schema',
                    'type_checking',
                    'performance',
                    'serialization',
                    'other'
                )
            ),
            CONSTRAINT triage_results_priority_check CHECK (
                priority IN ('critical', 'high', 'medium', 'low')
            ),
            CONSTRAINT triage_results_confidence_check CHECK (
                confidence >= 0 AND confidence <= 1
            )
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS triage_results")
