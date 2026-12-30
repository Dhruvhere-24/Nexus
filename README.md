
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

The existing installation has already been migrated. Use the project virtual environment for all commands.

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn main:app --host 127.0.0.1 --port 8000
```

## First installation on another machine

Use Python 3.13 and XAMPP MariaDB. Start MySQL. Set MYSQL_ROOT_PASSWORD in the process environment if your local root account requires a password. Keep .env and .env.test absent until setup creates them.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_db.py
.\.venv\Scripts\python.exe migrate_csv.py
.\.venv\Scripts\python.exe knowledge_base.py
```

- setup_db.py runs setup.sql, provisions separate local users and creates the InnoDB schema. The app account has SELECT, INSERT, UPDATE and DELETE rights only on nexus_store. The test account is restricted to nexus_store_test.
- Back up Data before importing. The one-time importer compares all ten CSV datasets against inserted values in a transaction and refuses a second import. The published demo admin password is replaced during import. Find the new admin123 password in INITIAL_ADMIN_PASSWORD in .env. Store it in your password manager and remove that line. Other legacy passwords upgrade to Argon2 on successful login.
- New orders store products, quantities, unit prices and transaction IDs. Historical CSV orders lack these fields. Orders retain payment status and monitoring holds delivery status. Payment approval remains a simulation.
- CSV files are snapshots. Back up MariaDB separately after migration. Keep the original CSVs, backups, vector_db and environment files private. The repository already tracks historical CSVs, including password hashes and conversations. Avoid publishing it with that history.
- Session cookies expire after eight hours. Set COOKIE_SECURE=1 in .env for HTTPS. Local HTTP uses 0. API writes require the X-Nexus header with value 1 and the same origin. The login and signup limit is ten attempts per minute per IP per process.
- Check XAMPP network access and root credentials before sharing this machine. The app does not change XAMPP settings.

## Assistant

LM Studio is optional. The defaults are http://localhost:1235/v1 and google/gemma-4-e2b. See .env.example for overrides. The model receives recent history (five turns), role-specific knowledge and read-only tools. Local commands handle writes independently of model availability.

| Chat message | Result |
|---|---|
| track ORD123 | Check your delivery status |
| notify me ORD123 | Subscribe to website updates |
| refund ORD123 | Open a support request for your order |
| update ORD123 to Delivered | Update shipment status as an admin |
| notify delayed customers | Send delayed-order notices as an admin |

Replace ORD123 with the real order ID. Admins manage knowledge through the dashboard. Prefix private filenames with admin, for example admin_rules.txt. Other text files are visible to customers. Save UTF-8 text up to 100 KB per upload. Role-specific Chroma collections refresh on the next retrieval. The first model setup needs internet access unless all-MiniLM-L6-v2 is cached. Runtime uses local embeddings with keyword fallback. This English model has limited Hinglish coverage.

## Tests

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q
node --test tests/frontend.test.js
```

The Python suite clears its dedicated nexus_store_test tables before and after each test. Keep that database disposable. Cache the embedding model before running the semantic retrieval test. The frontend tests use Node's built-in test runner.

**Developed by Dhruv Singh**
