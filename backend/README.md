# SmartDocs backend

FastAPI service for SmartDocs. MongoDB stores the documents. Sign-in is implemented. Invoice upload is not.

## Local commands

From this directory, with MongoDB reachable at `MONGODB_URI`:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m ruff format --check .
.\.venv\Scripts\python -m pytest
```

Copy the repository `.env.example` to `.env` before running the API or the seed. The seed also needs `SEED_ADMIN_PASSWORD` and `SEED_DEMO_PASSWORD`.

```powershell
.\.venv\Scripts\python -m scripts.seed
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

The worker process checks the database and then waits. It does not extract invoices.

```powershell
.\.venv\Scripts\python -m app.worker
```

Commands above are the intended local workflow. The root README records which of them were actually run on the development machine.
