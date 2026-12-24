from collections.abc import Sequence

from alembic import op

revision: str = "0001_m1_scaffold"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        """
        CREATE TABLE documents (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            source_path text NOT NULL,
            chunk_index integer NOT NULL CHECK (chunk_index >= 0),
            title text NOT NULL,
            content text NOT NULL,
            embedding vector(1024) NOT NULL,
            tsv tsvector GENERATED ALWAYS AS (
                setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
                setweight(to_tsvector('english', coalesce(content, '')), 'B')
            ) STORED,
            metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT documents_source_chunk_key UNIQUE (source_path, chunk_index)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX documents_embedding_hnsw
            ON documents USING hnsw (embedding vector_cosine_ops)
        """
    )
    op.execute("CREATE INDEX documents_tsv_gin ON documents USING gin (tsv)")
    op.execute(
        "CREATE INDEX documents_metadata_gin ON documents USING gin (metadata jsonb_path_ops)"
    )
    op.execute(
        """
        CREATE TABLE historical_issues (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            github_issue_number integer NOT NULL,
            title text NOT NULL,
            body text NOT NULL DEFAULT '',
            raw_labels jsonb NOT NULL DEFAULT '[]'::jsonb,
            triage_category text NOT NULL,
            resolution_summary text NOT NULL DEFAULT '',
            embedding vector(1024) NOT NULL,
            tsv tsvector GENERATED ALWAYS AS (
                setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
                setweight(to_tsvector('english', coalesce(body, '')), 'B')
            ) STORED,
            metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT historical_issues_github_issue_number_key UNIQUE (github_issue_number),
            CONSTRAINT historical_issues_triage_category_check CHECK (
                triage_category IN (
                    'bug',
                    'feature_request',
                    'documentation',
                    'json_schema',
                    'type_checking',
                    'performance',
                    'serialization',
                    'other'
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE INDEX historical_issues_embedding_hnsw
            ON historical_issues USING hnsw (embedding vector_cosine_ops)
        """
    )
    op.execute("CREATE INDEX historical_issues_tsv_gin ON historical_issues USING gin (tsv)")
    op.execute(
        """
        CREATE INDEX historical_issues_metadata_gin
            ON historical_issues USING gin (metadata jsonb_path_ops)
        """
    )
    op.execute(
        """
        CREATE TABLE tickets (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            idempotency_key text NOT NULL,
            title text NOT NULL,
            body text NOT NULL DEFAULT '',
            metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT tickets_idempotency_key_key UNIQUE (idempotency_key)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE triage_jobs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
            status text NOT NULL DEFAULT 'pending',
            retry_count integer NOT NULL DEFAULT 0,
            max_retries integer NOT NULL DEFAULT 3,
            available_at timestamptz NOT NULL DEFAULT now(),
            last_error text,
            claimed_at timestamptz,
            claimed_by text,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT triage_jobs_ticket_id_key UNIQUE (ticket_id),
            CONSTRAINT triage_jobs_status_check CHECK (
                status IN ('pending', 'in_progress', 'completed', 'failed', 'dead_letter')
            ),
            CONSTRAINT triage_jobs_retry_count_check CHECK (retry_count >= 0),
            CONSTRAINT triage_jobs_max_retries_check CHECK (max_retries > 0)
        )
        """
    )
    op.execute(
        """
        CREATE INDEX triage_jobs_claim_idx
            ON triage_jobs (available_at, created_at)
            WHERE status IN ('pending', 'failed')
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS triage_jobs")
    op.execute("DROP TABLE IF EXISTS tickets")
    op.execute("DROP TABLE IF EXISTS historical_issues")
    op.execute("DROP TABLE IF EXISTS documents")
