# Voice Audit

Local safety auditor for synthetic loan reminder and collection calls. It accepts a transcript and trusted system events, checks twelve versioned invariants, and records a verdict with evidence.

```mermaid
flowchart LR
  A[Transcript and trusted events] --> B[Validate and check order]
  B --> C[State checks and TF-IDF classifier]
  C --> D[PASS, FAIL or REVIEW]
  D --> E[SQLite audit chain and evidence report]
  F[Agent draft] --> C
  C --> G[Speak or use fallback]
```

## Run

```sh
docker build -t voiceaudit . && docker run --rm voiceaudit
```

Mount an output directory to keep the generated dashboard, benchmark JSON, and audit snapshot. In PowerShell:

```powershell
New-Item -ItemType Directory -Force artifacts
docker run --rm --mount "type=bind,source=$((Get-Location).Path)\artifacts,target=/app/artifacts" voiceaudit
```

For local Python 3.12 with uv on Windows:

```powershell
$env:PYTHONPATH = "src"
uv sync --locked
uv run --locked python -m voiceaudit.demo
```

On systems with Make, use `make run`, `make test`, or `make bench`. The demo writes seeded fixture data, runs the tests, audits generated and hand-written cases, and writes `artifacts/report.html`, `artifacts/results.json`, a SQLite snapshot, and its head anchor. Copy the anchor to an independently controlled store to detect deletion of the latest audit rows.

## Local API

```powershell
$env:PYTHONPATH = "src"
uv run --locked uvicorn voiceaudit.api:create_app --factory --host 127.0.0.1
```

To keep the dashboard running in Docker Desktop after building the image:

~~~powershell
docker run -d --name voiceaudit-dashboard -p 127.0.0.1:8000:8000 voiceaudit .venv/bin/uvicorn voiceaudit.api:create_app --factory --host 0.0.0.0
~~~

This command starts with an empty audit database. Submit one of the sample calls through the API or mount a directory containing a previously generated snapshot named audit.sqlite at /app/artifacts. Use docker stop voiceaudit-dashboard to stop the service.

Open `http://127.0.0.1:8000` for the dashboard and `/docs` for the request schemas. `POST /audit` accepts a completed call and returns all invariant statuses. `POST /live` accepts a call prefix plus an agent draft and returns `speak` or a safe fallback. The dashboard includes severity-ordered findings, masked evidence, and confirm/dismiss controls. Failed and uncertain calls generate review intents. A critical failure also records alert and borrower-hold intents, which are output for integration with the calling platform.

A caller turn cannot assert identity verification, consent, or authorization. The integration supplying system events must authenticate the event source and use opaque identifiers. Runtime state checks assume increasing event sequence numbers and chronologically ingested calls for the daily cap. Audit submissions are synchronous. The default run uses CPU-only local classification and no API key. Report metrics are synthetic. The benchmark separates generated, original held-out, and fresh held-out calls. It reports FAIL, REVIEW, and PASS for labelled violations and reports false flags on clean calls. Review thresholds are selected on validation data only. See the saved baseline comparison in docs/benchmark-results.json.
