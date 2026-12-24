# agentic-issue-triage

Python 3.12 service that triages GitHub issues over PostgreSQL 16 (`pgvector` + `tsvector`).

M1 delivers the project scaffold and Alembic schema for `documents`, `historical_issues`, `tickets`, and `triage_jobs`. M2 adds label taxonomy mapping, Markdown chunking, and fixture/GitHub corpus sources. Later milestones add embeddings, hybrid search, the job worker, FastAPI/Bedrock, and the UI.

Behaviour specs: [`specs/m1-scaffold-and-schema.md`](specs/m1-scaffold-and-schema.md), [`specs/m2-corpus-preparation-and-github-source.md`](specs/m2-corpus-preparation-and-github-source.md)

## Local stack

```bash
cp .env.example .env
docker compose up -d --wait
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
pytest
ruff check .
mypy src
```

`DATABASE_URL` defaults to `postgresql://triage:triage@localhost:5432/triage`. Tests run offline against real PostgreSQL 16.
