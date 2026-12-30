
# 🛍️ Nexus Store — AI Shopping & Order Support

**Nexus Store** is an AI-powered e-commerce prototype that combines online shopping with intelligent customer support.

Users can explore products, receive personalized recommendations, track orders, get automatic status updates, and request refunds through a conversational AI assistant. The platform also includes an admin dashboard for order monitoring, knowledge management, and agent activity review.

**Built with:** Python · FastAPI · Agno · LM Studio · RAG · JavaScript

## 📖 User Manual

For detailed installation instructions and guidance on using
the storefront, AI assistant, and admin dashboard, refer to
the user manual below.

[📄 Download User Manual](https://docs.google.com/document/d/1Y8inVdJ58j3xSLDcq2e3xM4I2JAGv7cw/edit?usp=drive_link&ouid=100236623612983213715&rtpof=true&sd=true)

---

## Run on Windows

Start MySQL in XAMPP, then double-click **start_nexus.bat**. Open http://127.0.0.1:8000. Stop the server with Ctrl+C in its terminal. The Python server uses a single worker and binds to the local machine. Apache is optional for phpMyAdmin.

For a fresh install complete setup below before launching. Existing installations should back up MariaDB and skip the seed import.

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn main:app --host 127.0.0.1 --port 8000
```

## First installation on another machine

Use Python 3.13, Node.js 22 or later with npm, and local MySQL or XAMPP MariaDB on port 3306. Start MySQL. Set MYSQL_ROOT_PASSWORD in the process environment if your local root account requires a password. Keep .env and .env.test absent until setup creates them.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_db.py
.\.venv\Scripts\python.exe migrate_csv.py
.\.venv\Scripts\python.exe security.py
.\.venv\Scripts\python.exe knowledge_base.py
```

- setup_db.py runs setup.sql, provisions separate local users and creates the InnoDB schema. The app account has SELECT, INSERT, UPDATE and DELETE rights only on nexus_store. The test account is restricted to nexus_store_test.
- The default import seeds only Data/products.csv. Run security.py locally to choose the first administrator ID and enter a password twice without echo. Further admins are created from an authenticated admin session.
- For a legacy installation use ` .\.venv\Scripts\python.exe migrate_csv.py --legacy D:\private\Data ` **instead of** the catalog seed and bootstrap. Use a clean schema. Nine CSVs are required, named users, admins, products, orders, monitoring, notifications, follow_ups, escalations and chat_memory. Each admin gets a new password interactively. The importer verifies values and rolls back on mismatch. Only import trusted private data. Replace any exposed user credentials before deployment. No activity CSV is required.
- Keep environment files private. Setup generates random database passwords. Use .env.example only as a settings reference. For an existing managed installation provide DATABASE_URL in .env and a separate .env.test with its own disposable schema and credentials. Never use the root account for the app. setup_db.py creates missing tables and does not alter existing ones. Review schema drift separately before upgrades.
- Session cookies expire after eight hours. Set COOKIE_SECURE=1 in .env for HTTPS. Local HTTP uses 0. API writes require the X-Nexus header with value 1 and the same origin. The login and signup limit is ten attempts per minute per IP per process.
- Check XAMPP network access and root credentials before sharing this machine. The app does not change XAMPP settings.

## Architecture and trust boundaries

The browser serves a same-origin storefront and dashboard from FastAPI. SQLAlchemy Core runs parameterized queries through PyMySQL against InnoDB. Accounts have unique normalized IDs. Sessions, credentials and orders reference accounts. Order items reference orders and products. Checkout locks products in sorted order, verifies quantity and price, then commits stock, lines, order, monitoring and notification together. Payment approval is simulated. The browser persists a request ID for retries. Reuse the same request_id for retries from API clients. A duplicate returns 409. Older clients omitting it have stock checks only.

Argon2 protects new passwords. Valid legacy hashes upgrade on login. Only a digest of the random session token is stored. Login rotates the cookie, logout revokes it and POST /api/auth/password takes current_password and new_password and invalidates every session. Cookies use HttpOnly and SameSite Strict. Behind TLS configure trusted proxy forwarding and COOKIE_SECURE=1. Serve on one origin and preserve Host. The API requires X-Nexus on writes and checks Origin when sent and Fetch Metadata. The CSP permits local scripts, Google Fonts and Unsplash images. Markdown uses markdown-it with HTML and images disabled, HTTP(S) link validation and a DOMPurify tag allowlist.

## Assistant

LM Studio is optional. The defaults are http://localhost:1235/v1 and google/gemma-4-e2b. See .env.example for overrides. The model receives recent history (five turns), role-specific knowledge and read-only tools. Local commands handle writes independently of model availability.

| Chat message | Result |
|---|---|
| add iPhone 17 to cart | Add one available item to the current browser cart. Only the shopper can check out. |
| track ORD123 | Check your delivery status |
| notify me ORD123 | Subscribe to website updates |
| refund ORD123 | Open a support request for your order |
| update ORD123 to Delivered | Update shipment status as an admin |
| notify delayed customers | Send delayed-order notices as an admin |

Replace ORD123 with the real order ID. Admins manage knowledge through the dashboard. Prefix private filenames with admin, for example admin_rules.txt. Other text files are visible to customers. Save UTF-8 text up to 100 KB per upload. Upload and delete refresh both role-specific Chroma indexes immediately. Use Sync index to retry after an outage. The first model setup needs internet access unless all-MiniLM-L6-v2 is cached. Runtime uses local embeddings with keyword fallback. This English model has limited Hinglish coverage.

### Refund requests and admin review

Send `refund ORD123: damaged screen` with your own order ID, or say `mujhe refund chahiye` and reply with the ID. The server checks ownership in orders. One request per order is allowed. Admins can search Escalations, filter by status, download a current CSV and approve or reject an open request. The decision is final and notifies the customer. Approval does not transfer money.

MariaDB is authoritative. Data/escalations.csv is a private snapshot refreshed after submission and review. It contains the request ID, account name, order ID, product names, order total, message, creation time and status. Older orders may have no line items or total. If Excel locks the file, close it and run ` .\.venv\Scripts\python.exe escalations.py ` to refresh. Archive any populated legacy CSV before refreshing. Never publish this file.

### Retrieval and failure handling

knowledge_base.py downloads the embedding model on first setup and builds persistent Chroma collections in vector_db. Paragraphs are split into overlapping 800-character chunks and deduplicated. Normalized embeddings use cosine distance with separate role collections and metadata filters. RAG_TOP_K defaults to 4 (1 to 20). RAG_MIN_SCORE defaults to 0.32 (0 to 1). Tune on representative questions. An empty or below-threshold search reports missing evidence. Backend errors trigger keyword matching. Keep knowledge files backed up and review them before publication.

Agno gets a JSON question with separate untrusted history and reference fields. Backend rules check the role, arguments and order ownership. Only allowlisted read functions reach the model. A provider error can retry once. The model call waits at most 25 seconds with four concurrent workers. An already-running read can finish after timeout. SQL has connection, socket and row-lock timeouts. Writes are never automatically retried by the assistant. Configure LMSTUDIO_BASE_URL, LMSTUDIO_MODEL and optionally LMSTUDIO_API_KEY for a trusted endpoint. Do not send private conversations to unapproved providers.

Tool outcomes and activity metadata are stored in MariaDB. The admin activity panel displays newest matching logs first (Top 5, Top 10 or All). New logs store questions and replies after pattern-based redaction. Older logs are filtered on display. Download all logs (CSV) exports the entire history, regardless of display filters, with the same filtered account IDs, questions and replies. Keep exports private. Redaction cannot detect every form of personal data. Review access and retention. Chat memory still stores five turns per account for context. Treat this database, old logs and backups as private. Limit access and define retention before serving real customers.

## Tests

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q
npm ci --ignore-scripts
node --test tests/frontend.test.js
```

The Python suite clears its dedicated nexus_store_test tables before and after each test. Keep that database disposable. Cache the embedding model before running the semantic retrieval test. The frontend tests use Node's built-in test runner.

## Deployment limits and publication

Use one worker for local rate limiting, file locking and embedded Chroma. For public deployment add shared throttling, TLS, request-size limits at the proxy, monitored backups and a privacy review. Model prose can still be wrong. Verify stock, refunds and order state against MariaDB. The strict script policy also blocks the default interactive FastAPI documentation assets. The schema is available at /openapi.json.

Never publish the existing Git history unchanged. Historical account hashes, conversation data and demo credentials must be treated as exposed. Rotate affected credentials and revoke old sessions. Keep a private backup. For a new submission extract the reviewed source-only ZIP into an empty directory, inspect it, then run:

```powershell
git init
git add .
git diff --cached --stat
git commit -m "Initial Nexus submission"
```

Do not copy .git or push old branches. For a previously shared repository, coordinate removal with maintainers and collaborators using [GitHub's sensitive-data guide](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository). A new snapshot cannot remove copies already distributed.

**Developed by Dhruv Singh**
