# Nexus implementation and validation report

## Scope

Changes extend the existing FastAPI, SQLAlchemy, Agno and Chroma application. The working tree already contained edits, including static/style.css and a local activity.py. Those edits were retained. No remote operations, history rewrites or production migrations were run.

| Area | Files changed | Outcome |
| --- | --- | --- |
| Server and identity | main.py, security.py | Origin, Fetch Metadata and custom header checks, CSP and browser permissions, generic validation errors, HTTPS cookies, password verification under row locks, session revocation and local initial admin creation |
| Data | database.py, orders.py, setup_db.py, migrate_csv.py | Connection and lock deadlines, hidden SQL parameters, duplicate checkout protection via user-scoped request IDs and unique transaction IDs, price validation, catalog-only seed and explicit private legacy import |
| Assistant | agent_service.py, user_tools.py, activity.py | Per-call database role checks, separate read and write lists, argument and result validation, role-specific model registration, four concurrent jobs, bounded retry, fallback and SQL activity metadata instead of CSV transcripts |
| Retrieval | knowledge_base.py | Deduplicated overlapping chunks, role metadata and collection separation, configurable top-k and cosine threshold, removal of stale entries, explicit empty searches and filtered keyword fallback |
| Browser | static/index.html, static/app.js | Event listeners compatible with CSP, safe text rendering, escaped dynamic template values, sanitized Markdown, image host checks, retry ID persistence and generic service errors |
| Tests | tests/test_store.py, tests/frontend.test.js | Isolated SQL fixtures, schema inspection, concurrent replay, revoked sessions, failure handling, tool registration, retrieval and jsdom-based security tests |
| Configuration | .env.example, .gitignore, README.md | Placeholders, local file exclusions, migration and deployment runbook |

New files include package.json, package-lock.json, static/missing.svg, static/vendor/purify.min.js (DOMPurify 3.5.2), static/vendor/dompurify.LICENSE and this report. The previously untracked activity.py is required in the submission. Nexus-submission.zip is an ignored source snapshot.

Removed from Git tracking only were nine operational CSVs (admins, users, orders, monitoring, notifications, escalations, follow_ups, chat_memory and agent_logs) and four compiled cache files. Data/products.csv remains the public catalog. The local .env was already ignored and no .env path was found in the four reachable commits. A pattern scan of source and history identified demo credentials and historical account data. Current code matches included generated setup strings and synthetic test inputs. This is not an exhaustive secret audit. Rotate exposed credentials, revoke old sessions and follow README publication guidance. Do not push the original history unchanged.

## Verification

- Python 3.13 compilation of top-level modules and tests succeeded.
- 24 pytest cases passed in both the existing environment and a fresh isolated installation. The existing environment emitted a Starlette TestClient deprecation warning. Tests use the disposable nexus_store_test schema as nexus_test and clear it before and after tests.
- 9 Node tests passed. Tests exercise DOMPurify, unsafe URLs, literal chat text, preview escaping, events without inline handlers, cart limits and API failures. No complete browser or payment processor test was performed.
- SQL inspection compared declared foreign keys and unique constraints against the test schema. Both catalog-only and nine-file synthetic legacy migration paths passed. Non-catalog legacy tables included empty fixtures. Existing production data was not used for destructive verification. Root provisioning on a new database server and cross-version MySQL compatibility remain unverified.
- Real local MiniLM and ephemeral Chroma passed role isolation and update/deletion checks. Missing dependencies and low similarity were simulated. A synthetic standalone LM Studio question returned the expected seven-day window. This does not establish model accuracy on arbitrary prompts.
- Uvicorn in a temporary clean copy using test configuration returned HTTP 200 for /, /static/app.js and /api/products. A clean uv install and uv pip check succeeded for 127 packages. The original system-site-enabled virtual environment has unrelated Streamlit 1.45 conflicts with Pillow 13 and protobuf 7. Use a dedicated environment as in README.
- git diff --check passed. No history changes were made. Git removals are staged, source edits and new files remain in the working tree.

## Limits

Use the README for first installation, security settings and migration. The local deployment uses one worker. Locks and request deadlines limit waiting but cannot forcibly terminate a running model thread. A duplicate key returns 409, and legacy requests without a key can be repeated. Model answers can contain unsupported statements. Admin logs include filtered text. SQL chat memory and account-linked tool events require privacy controls. The password endpoint has no dedicated UI. A production release still needs deployment-specific TLS, backups, data retention, shared throttling at scale and a review of legacy credentials.

## Run from PowerShell after setup

```powershell
.\.venv\Scripts\python.exe -m compileall -q (Get-ChildItem -File -Filter *.py).FullName tests
.\.venv\Scripts\python.exe -m pytest -q
npm ci --ignore-scripts
node --test tests/frontend.test.js
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

## Refund workflow update

escalations.py manages the admin queue, private CSV snapshot, final decisions and notifications. user_tools.py verifies order ownership and supports explicit Hinglish and two-step requests. main.py enforces admin access for review and download. migrate_csv.py accepts snapshot columns. The dashboard uses static/index.html, static/app.js and static/style.css. The expanded tests cover review, duplicate requests, authorization, export and safe UI rendering. The original validation counts above refer to the earlier hardening pass.

After the refund update, 26 backend and 10 frontend tests passed.

## Admin activity update

The dashboard now shows account names and filtered questions and replies for admins. The Excel-compatible CSV includes all filtered conversations, newest first. Pattern-based filtering has limits. No historical records were rewritten. The display defaults to five recent matches and supports ten or all. The separate static/admin.css stylesheet covers the responsive workspace. Chrome layout checks used synthetic data at 390 and 1300 pixels.

Current validation passed 27 backend tests and 11 frontend tests.
