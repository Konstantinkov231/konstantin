# LeadFlow — Lead Intake API & CSV Automation

**Turn a spreadsheet of enquiries into a searchable, validated lead pipeline.**

A personal portfolio demo combining **C# / ASP.NET Core**, **REST API design**, **Python automation**, and **Docker**. This is a demonstration project, not a client delivery or a production service.

## The business scenario

A small team receives enquiries in CSV files. Manual copying can introduce duplicate records and makes follow-up difficult. LeadFlow demonstrates a focused solution: validate incoming leads, reject duplicate email addresses, and track follow-up status through an API.

## What this demo implements

- API-key protected lead endpoints; public health endpoint.
- Name and email validation with explicit HTTP error responses.
- Case-insensitive duplicate email detection, including concurrent requests protected by a lock.
- Status updates: `new`, `contacted`, `qualified`, `closed`.
- Filtering and bounded pagination.
- Python CSV importer with dry-run mode, duplicate handling, timeouts, and a JSON summary.
- Multi-stage Docker build running as a non-root user.
- Integration tests that launch the API and exercise real HTTP requests.

## Architecture

The Python CLI reads a CSV file and posts validated rows to an ASP.NET Core Minimal API. A synchronized in-memory store holds leads for the lifetime of the process. Docker packages the API; the importer runs separately on the host.

## Run locally

Requires .NET SDK 10 and Python 3.10+; Python uses only the standard library.

```bash
cd demos/leadflow
export API_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
dotnet run --urls http://127.0.0.1:8080
```

In a second terminal, set `API_KEY` to the same value as the server, then:

```bash
python3 import_leads.py sample-leads.csv --dry-run
python3 import_leads.py sample-leads.csv
```

Dry-run checks required fields, length limits, a basic email shape, and duplicates within the CSV. The API applies authoritative email validation. `created` in dry-run output means locally accepted rows; no records are sent or stored.

Expected first import into an empty server:

```json
{"dryRun": false, "created": 2, "duplicates": 1, "invalid": 0, "failed": 0}
```

Repeating the import creates zero records and reports three duplicates. Exit code is `0` for success (including duplicates), `1` for invalid rows or failed requests, and `2` for file or configuration errors.

## API examples

```bash
curl -s http://127.0.0.1:8080/health

curl -i http://127.0.0.1:8080/api/leads \
  -H "X-API-Key: $API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Taylor Demo","email":"taylor@example.com"}'

curl -s 'http://127.0.0.1:8080/api/leads?status=new&page=1&pageSize=20' \
  -H "X-API-Key: $API_KEY"
```

Use the returned `id` in the status update:

```bash
curl -X PATCH http://127.0.0.1:8080/api/leads/LEAD_ID/status \
  -H "X-API-Key: $API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"status":"contacted"}'
```

| Endpoint | Success | Main error responses |
|---|---|---|
| `GET /health` | 200 | — |
| `POST /api/leads` | 201 | 400 invalid input, 401 missing/invalid key, 409 duplicate email |
| `GET /api/leads` | 200 | 400 invalid filter/pagination, 401 |
| `GET /api/leads/{id}` | 200 | 401, 404 missing lead |
| `PATCH /api/leads/{id}/status` | 200 | 400 invalid status, 401, 404 |

## Docker

```bash
export API_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
docker compose up --build
```

The Compose port is bound to localhost. Run the importer as above. Docker execution must be verified in an environment with Docker installed.

## Verify

```bash
dotnet build -c Release
python3 test_api.py
```

Tests cover authentication, creation/retrieval, validation, duplicate handling, status filtering, invalid pagination, missing records, CSV dry-run, and repeated imports. They use local port `18089` and a synthetic test key.

### Validation status

- Release build: passed with zero warnings and errors on .NET SDK 10.0.403.
- Python syntax checks and sample CSV dry-run: passed.
- HTTP integration suite: included, but not verified successfully in the authoring environment; the API process did not become reachable during startup.
- Docker execution: not verified; Docker daemon access was denied in the authoring environment.

Run the integration suite and container locally before treating this demo as validated end to end.

## Scope and next steps

Data is **in memory and resets on restart**. There is no user interface, database, tenant isolation, role management, TLS termination, rate limiting, or automatic retry of failed imports. The importer sends a shared API key; use HTTPS for remote connections. Do not expose this demo directly as a production CRM.

A production extension could add PostgreSQL with a unique email constraint, database migrations, per-user access, audit history, and a persistent background import queue. These features are not implemented here.

## Relevant services

This example shows the type of deliverables available for a scoped backend or automation task: an API, validation rules, an importer, integration tests, and setup instructions. For an enquiry, provide your input format, required workflow, existing stack, and acceptance criteria.
