# Nexus Store — AI Shopping & Order Support Demo

Nexus Store is a FastAPI-based e-commerce demo with a responsive storefront, admin operations dashboard, CSV-backed order monitoring, RAG knowledge files, and an AI shopping/support assistant powered by Agno + an OpenAI-compatible LM Studio endpoint.

## Features

### Storefront
- Product catalogue loaded from `Data/products.csv`
- Search and category filtering
- Local cart with quantity and checkout flow
- User signup/login with PBKDF2 password hashing
- Order creation with confirmation notifications

### AI assistant
- Product recommendations
- RAG context from UTF-8 `.txt` files in `knowledge/`
- Order tracking through `Data/monitoring.csv`
- Follow-up tool that watches an order for status changes
- Refund workflow that writes an open request to `Data/escalations.csv`
- Persistent per-user conversational memory containing only the latest **5 user/assistant turns**
- Local fallback behaviour when LM Studio is unavailable
- Agent activity logs for admin review

### Order follow-up notifications
When a user asks the assistant to follow an order:

1. `follow_up(order_id)` reads the current order from `monitoring.csv`.
2. A watcher is stored in `Data/follow_ups.csv` with the last known status.
3. The browser polls `/api/notifications` every 5 seconds while the user is signed in.
4. The backend compares the watcher with the latest `monitoring.csv` value.
5. If the status changed, a notification is written to `notifications.csv` and displayed as an on-page toast.
6. The watcher is updated to the new status so the same change is not notified twice.

This also detects status changes made directly in `monitoring.csv`, not only changes made from the admin dashboard.

### Refund escalation
`Data/escalations.csv` is used for refund requests. The assistant needs an order ID before submitting the request and validates that the order belongs to the signed-in user.

Expected assistant response after a valid request:

> Your refund request has been sent to our support team. A team member will contact you shortly with the next steps.

Duplicate open refund requests for the same user/order are not added repeatedly.

### Admin dashboard
- Create another admin account
- View and update order monitoring status
- Upload/list/delete RAG knowledge `.txt` files
- Review/download assistant logs

## Project structure

```text
Project 2/
├── main.py                 # FastAPI application and API routes
├── user_tools.py           # User AI tools: recommendations, tracking, follow-up, refund
├── admin_tools.py          # Admin AI tools
├── knowledge_base.py       # RAG knowledge retrieval
├── requirements.txt
├── README.md
├── static/
│   ├── index.html
│   ├── style.css
│   └── app.js
├── knowledge/
│   ├── admin_rules.txt
│   ├── product_knowledge.txt
│   └── user_rules.txt
└── Data/
    ├── users.csv
    ├── admins.csv
    ├── products.csv
    ├── orders.csv
    ├── monitoring.csv
    ├── follow_ups.csv
    ├── notifications.csv
    ├── escalations.csv
    ├── chat_memory.csv
    └── agent_logs.csv
```

## Installation

### 1. Requirements
- Python 3.10 or newer recommended
- pip
- Optional: LM Studio for the live LLM assistant

### 2. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install packages

```bash
pip install -r requirements.txt
```

### 4. Optional — configure LM Studio

Start an OpenAI-compatible local server in LM Studio. The application defaults to:

```text
Base URL: http://localhost:1235/v1
Model:    google/gemma-4-e2b
API key:  not-needed
```

You can override these values with environment variables.

Windows PowerShell:

```powershell
$env:LMSTUDIO_BASE_URL="http://localhost:1235/v1"
$env:LMSTUDIO_MODEL="google/gemma-4-e2b"
$env:LMSTUDIO_API_KEY="not-needed"
```

macOS/Linux:

```bash
export LMSTUDIO_BASE_URL="http://localhost:1235/v1"
export LMSTUDIO_MODEL="google/gemma-4-e2b"
export LMSTUDIO_API_KEY="not-needed"
```

If LM Studio is not running, the app automatically uses its local RAG/tool fallback logic.

### 5. Run the application

From the project directory:

```bash
uvicorn main:app --reload
```

Then open:

```text
http://127.0.0.1:8000
```

## Default admin

The application creates this admin account when `admins.csv` does not already exist:

```text
User ID:  admin123
Password: admin123pass
```

For a real deployment, replace the demo credential and move authentication/storage to a production database and secret-management system.

## Main CSV files

### `monitoring.csv`
Source of truth used by the user `track_order` and `follow_up` tools.

```text
order_id,user_id,status,updated_at
```

### `follow_ups.csv`
Stores orders the user asked Nexus to monitor.

```text
user_id,order_id,last_status,created_at,updated_at
```

### `notifications.csv`
Stores checkout and order-status notifications.

```text
user_id,message,created_at,is_read
```

### `escalations.csv`
Stores validated refund requests.

```text
user_id,message,created_at,status
```

### `chat_memory.csv`
Stores at most the latest five conversational turns per user.

```text
user_id,user_message,assistant_reply,created_at
```

## Example assistant flows

### Track an order

```text
User: Track order ORD990166
Assistant: Order ORD990166 status: Waiting for stock. ...
```

### Follow an order

```text
User: Follow up ORD990166 and notify me
Assistant: I am following order ORD990166... I will notify you on the website when it changes.
```

After an admin or external process changes that order's status in `monitoring.csv`, the signed-in user receives a web notification.

### Request a refund

```text
User: I want a refund for ORD990166
Assistant: Your refund request has been sent to our support team. A team member will contact you shortly with the next steps.
```

If no order ID is supplied, Nexus asks for it before writing any escalation.

## Quick validation

Check Python syntax:

```bash
python -m py_compile main.py user_tools.py admin_tools.py knowledge_base.py
```

Check browser JavaScript syntax if Node.js is installed:

```bash
node --check static/app.js
```

## Notes for production

This project intentionally uses CSV files for a lightweight demo. For production use, move users, sessions, orders, follow-up watchers, chat memory, notifications, and escalations to a transactional database. Add proper session expiry, CSRF/security controls where appropriate, rate limiting, structured logging, and background/event-driven notification processing.
