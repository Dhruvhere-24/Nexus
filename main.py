from __future__ import annotations
import csv, hashlib, os, secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from admin_tools import AdminTools
from knowledge_base import KNOWLEDGE, retrieve_context
from user_tools import UserTools
ROOT = Path(__file__).parent
DATA = ROOT / 'Data'
USERS = DATA / 'users.csv'
ADMINS = DATA / 'admins.csv'
PRODUCTS = DATA / 'products.csv'
MONITORING = DATA / 'monitoring.csv'
NOTIFICATIONS = DATA / 'notifications.csv'
FOLLOW_UPS = DATA / 'follow_ups.csv'
CHAT_MEMORY = DATA / 'chat_memory.csv'
AGENT_LOGS = DATA / 'agent_logs.csv'
SESSIONS = {}
app = FastAPI(title='Nexus Store')
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')

def password_hash(p):
    return hashlib.pbkdf2_hmac('sha256', p.encode(), b'nexus-auth-v1', 120000).hex()

def ensure_csv(path, fields, rows=None):
    if not path.exists():
        with path.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows or [])

def initialize_data():
    DATA.mkdir(exist_ok=True)
    ensure_csv(USERS, ['user_id', 'password_hash', 'created_at'])
    ensure_csv(ADMINS, ['user_id', 'password_hash', 'created_at'], [{'user_id': 'admin123', 'password_hash': password_hash('admin123pass'), 'created_at': datetime.now(timezone.utc).isoformat()}])
    ensure_csv(DATA / 'orders.csv', ['order_id', 'user_id', 'status', 'tracking_id', 'updated_at'])
    ensure_csv(NOTIFICATIONS, ['user_id', 'message', 'created_at', 'is_read'])
    ensure_csv(DATA / 'escalations.csv', ['user_id', 'message', 'created_at', 'status'])
    ensure_csv(MONITORING, ['order_id', 'user_id', 'status', 'updated_at'])
    ensure_csv(FOLLOW_UPS, ['user_id', 'order_id', 'last_status', 'created_at', 'updated_at'])
    ensure_csv(CHAT_MEMORY, ['user_id', 'user_message', 'assistant_reply', 'created_at'])
    ensure_csv(AGENT_LOGS, ['user_id', 'role', 'query', 'reply', 'source', 'created_at'])
initialize_data()

def read_rows(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))

def append_row(path, row):
    with path.open('a', encoding='utf-8', newline='') as f:
        csv.DictWriter(f, fieldnames=list(row)).writerow(row)


def write_rows(path, fieldnames, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def add_notification(user_id, message):
    existing = read_rows(NOTIFICATIONS)
    if any(
        row['user_id'] == user_id
        and row['message'] == message
        and row['is_read'].lower() == 'false'
        for row in existing
    ):
        return

    append_row(
        NOTIFICATIONS,
        {
            'user_id': user_id,
            'message': message,
            'created_at': datetime.now(timezone.utc).isoformat(),
            'is_read': 'false',
        },
    )


def sync_follow_up_notifications(user_id=None, order_id=None):
    watchers = read_rows(FOLLOW_UPS)
    monitoring_rows = read_rows(MONITORING)
    changed = False

    for watcher in watchers:
        if user_id and watcher['user_id'] != user_id:
            continue
        if order_id and watcher['order_id'] != order_id:
            continue

        current = next(
            (
                row for row in monitoring_rows
                if row['order_id'] == watcher['order_id']
                and row['user_id'] == watcher['user_id']
            ),
            None,
        )
        if not current or current['status'] == watcher['last_status']:
            continue

        old_status = watcher['last_status']
        new_status = current['status']
        add_notification(
            watcher['user_id'],
            f"Order {watcher['order_id']} changed from {old_status} to {new_status}.",
        )
        watcher['last_status'] = new_status
        watcher['updated_at'] = datetime.now(timezone.utc).isoformat()
        changed = True

    if changed:
        write_rows(
            FOLLOW_UPS,
            ['user_id', 'order_id', 'last_status', 'created_at', 'updated_at'],
            watchers,
        )


def recent_chat_memory(user_id, limit=5):
    rows = [row for row in read_rows(CHAT_MEMORY) if row['user_id'] == user_id]
    return rows[-limit:]


def store_chat_memory(user_id, user_message, assistant_reply, limit=5):
    all_rows = read_rows(CHAT_MEMORY)
    others = [row for row in all_rows if row['user_id'] != user_id]
    mine = [row for row in all_rows if row['user_id'] == user_id]
    mine.append(
        {
            'user_id': user_id,
            'user_message': user_message,
            'assistant_reply': assistant_reply,
            'created_at': datetime.now(timezone.utc).isoformat(),
        }
    )
    mine = mine[-limit:]
    write_rows(
        CHAT_MEMORY,
        ['user_id', 'user_message', 'assistant_reply', 'created_at'],
        others + mine,
    )

def auth(authorization: Optional[str]=Header(default=None)):
    user = SESSIONS.get(authorization.removeprefix('Bearer ') if authorization else '')
    if not user:
        raise HTTPException(401, 'Please sign in to continue.')
    return user

def admin_only(authorization=None):
    user = auth(authorization)
    if user['role'] != 'admin':
        raise HTTPException(403, 'Admin access required.')
    return user

def get_products():
    rows = read_rows(PRODUCTS)
    for p in rows:
        p['price'] = float(p['price'])
        p['discount_price'] = float(p['discount_price'])
        p['rating'] = float(p['rating'])
        p['total_reviews'] = int(p['total_reviews'])
        p['stock_quantity'] = int(p['stock_quantity'])
    return [p for p in rows if p['is_active'].lower() == 'true']

class Credentials(BaseModel):
    user_id: str
    password: str

class Order(BaseModel):
    items: list[dict]
    total: float
    customer_name: str = 'Nexus Shopper'

class AssistantMessage(BaseModel):
    message: str

class KnowledgeFile(BaseModel):
    filename: str
    content: str = ''

class StatusUpdate(BaseModel):
    status: str

@app.get('/')
def home():
    return FileResponse(ROOT / 'static' / 'index.html')

@app.post('/api/auth/signup')
def signup(body: Credentials):
    uid = body.user_id.strip()
    if len(uid) < 3 or len(body.password) < 4:
        raise HTTPException(400, 'ID must be 3+ characters and password 4+ characters.')
    if any((x['user_id'].lower() == uid.lower() for x in read_rows(USERS) + read_rows(ADMINS))):
        raise HTTPException(409, 'This ID is already in use.')
    append_row(USERS, {'user_id': uid, 'password_hash': password_hash(body.password), 'created_at': datetime.now(timezone.utc).isoformat()})
    return login(body)

@app.post('/api/auth/login')
def login(body: Credentials):
    uid = body.user_id.strip()
    found = next((x for x in read_rows(ADMINS) if x['user_id'] == uid), None)
    role = 'admin' if found else 'user'
    found = found or next((x for x in read_rows(USERS) if x['user_id'] == uid), None)
    if not found or not secrets.compare_digest(found['password_hash'], password_hash(body.password)):
        raise HTTPException(401, 'Incorrect ID or password.')
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = {'user_id': uid, 'role': role}
    return {'token': token, 'user_id': uid, 'role': role}

@app.post('/api/admin/create')
def create_admin(body: Credentials, authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    uid = body.user_id.strip()
    if len(uid) < 3 or len(body.password) < 4:
        raise HTTPException(400, 'ID must be 3+ characters and password 4+ characters.')
    if any((x['user_id'].lower() == uid.lower() for x in read_rows(USERS) + read_rows(ADMINS))):
        raise HTTPException(409, 'This ID is already in use.')
    append_row(ADMINS, {'user_id': uid, 'password_hash': password_hash(body.password), 'created_at': datetime.now(timezone.utc).isoformat()})
    return {'message': 'Admin account created.'}

def knowledge_path(filename: str) -> Path:
    path = KNOWLEDGE / Path(filename).name
    if path.suffix.lower() != '.txt' or path.name != filename or (not filename.strip()):
        raise HTTPException(400, 'Only safe .txt knowledge files are allowed.')
    return path

@app.get('/api/admin/knowledge')
def list_knowledge(authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    return [{'filename': p.name, 'content': p.read_text(encoding='utf-8')} for p in sorted(KNOWLEDGE.glob('*.txt'))]

@app.post('/api/admin/knowledge')
def save_knowledge(body: KnowledgeFile, authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    path = knowledge_path(body.filename)
    path.write_text(body.content, encoding='utf-8')
    return {'message': f'{path.name} saved.'}

@app.post('/api/admin/knowledge/upload')
async def upload_knowledge(file: UploadFile=File(...), authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    path = knowledge_path(file.filename or '')
    try:
        content = (await file.read()).decode('utf-8')
    except UnicodeDecodeError:
        raise HTTPException(400, 'Upload a UTF-8 encoded .txt file.')
    if not content.strip():
        raise HTTPException(400, 'Knowledge file cannot be empty.')
    path.write_text(content, encoding='utf-8')
    return {'message': f'{path.name} uploaded.'}

@app.delete('/api/admin/knowledge/{filename}')
def delete_knowledge(filename: str, authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    path = knowledge_path(filename)
    if not path.exists():
        raise HTTPException(404, 'Knowledge file not found.')
    path.unlink()
    return {'message': f'{path.name} deleted.'}

@app.get('/api/admin/monitoring')
def monitoring(authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    return read_rows(MONITORING)

@app.post('/api/admin/monitoring/{order_id}')
def update_monitoring(order_id: str, body: StatusUpdate, authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    allowed = {'Shipping', 'Out of stock', 'Waiting for stock', 'Dispatch', 'Delivered'}
    if body.status not in allowed:
        raise HTTPException(400, 'Invalid order status.')
    data = read_rows(MONITORING)
    record = next((x for x in data if x['order_id'] == order_id), None)
    if not record:
        raise HTTPException(404, 'Order not found.')
    record['status'] = body.status
    record['updated_at'] = datetime.now(timezone.utc).isoformat()
    with MONITORING.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['order_id', 'user_id', 'status', 'updated_at'])
        w.writeheader()
        w.writerows(data)
    sync_follow_up_notifications(order_id=order_id)
    return {'message': 'Order status updated. Follow-up customers will be notified.'}

@app.get('/api/admin/agent-logs')
def agent_logs(authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    return read_rows(AGENT_LOGS)[-200:][::-1]

@app.get('/api/admin/agent-logs/download')
def download_agent_logs(authorization: Optional[str]=Header(default=None)):
    admin_only(authorization)
    from fastapi.responses import FileResponse
    return FileResponse(AGENT_LOGS, media_type='text/csv', filename='nexus-agent-logs.csv')

@app.get('/api/products')
def products(q: Optional[str]=None, category: Optional[str]=None):
    catalog = get_products()
    if q:
        needle = q.lower()
        catalog = [p for p in catalog if needle in (p['product_name'] + p['brand'] + p['description']).lower()]
    return [p for p in catalog if not category or category == 'all' or p['category_id'] == category]

@app.post('/api/checkout')
def checkout(order: Order, authorization: Optional[str]=Header(default=None)):
    user = auth(authorization)
    if not order.items or order.total <= 0:
        raise HTTPException(400, 'Your cart is empty.')
    tx = 'NX' + str(secrets.randbelow(900000) + 100000)
    oid = 'ORD' + str(secrets.randbelow(900000) + 100000)
    now = datetime.now(timezone.utc).isoformat()
    append_row(DATA / 'orders.csv', {'order_id': oid, 'user_id': user['user_id'], 'status': 'Payment approved — preparing shipment', 'tracking_id': '', 'updated_at': now})
    append_row(MONITORING, {'order_id': oid, 'user_id': user['user_id'], 'status': 'Waiting for stock', 'updated_at': now})
    add_notification(user['user_id'], f'Order {oid} is confirmed.')
    return {'approved': True, 'transaction_id': tx, 'order_id': oid, 'message': 'Payment approved'}

@app.get('/api/notifications')
def notifications(authorization: Optional[str]=Header(default=None)):
    user = auth(authorization)
    sync_follow_up_notifications(user_id=user['user_id'])
    return [
        row for row in read_rows(NOTIFICATIONS)
        if row['user_id'] == user['user_id']
    ]


@app.post('/api/notifications/read')
def mark_notifications_read(authorization: Optional[str]=Header(default=None)):
    user = auth(authorization)
    rows = read_rows(NOTIFICATIONS)
    changed = False

    for row in rows:
        if row['user_id'] == user['user_id'] and row['is_read'].lower() == 'false':
            row['is_read'] = 'true'
            changed = True

    if changed:
        write_rows(
            NOTIFICATIONS,
            ['user_id', 'message', 'created_at', 'is_read'],
            rows,
        )

    return {'message': 'Notifications marked as read.'}

@app.post('/api/assistant')
def assistant(body: AssistantMessage, authorization: Optional[str]=Header(default=None)):
    user = auth(authorization)
    context = retrieve_context(body.message, user['role'])
    tools = AdminTools(user['user_id']) if user['role'] == 'admin' else UserTools(user['user_id'])
    try:
        from agno.agent import Agent
        from agno.models.openai import OpenAIChat
        model = OpenAIChat(id=os.getenv('LMSTUDIO_MODEL', 'google/gemma-4-e2b'), base_url=os.getenv('LMSTUDIO_BASE_URL', 'http://localhost:1235/v1'), api_key=os.getenv('LMSTUDIO_API_KEY', 'not-needed'))
        memory = recent_chat_memory(user['user_id'])
        memory_text = '\n'.join(
            f"User: {item['user_message']}\nAssistant: {item['assistant_reply']}"
            for item in memory
        ) or 'No previous chat history.'
        instructions = [
            f"You are Nexus assistant. Role: {user['role']}. Use only tools provided.",
            f"Knowledge: {context}",
            f"Recent conversation memory (last 5 turns):\n{memory_text}",
            "For order tracking, use track_order which reads monitoring.csv. "
            "When the user asks to be notified about an order, use follow_up. "
            "When the user explicitly requests a refund, use request_refund. "
            "Do not create a refund escalation unless the user is asking for a refund.",
        ]
        agent = Agent(
            model=model,
            tools=tools.functions(),
            instructions=instructions,
            markdown=False,
        )
        reply = str(agent.run(body.message).content)
        source = 'Agno + LM Studio'
    except Exception:
        reply = tools.local_reply(body.message, context)
        source = 'Local RAG fallback — load the LM Studio model to enable live AI tools'
    append_row(AGENT_LOGS, {'user_id': user['user_id'], 'role': user['role'], 'query': body.message, 'reply': reply, 'source': source, 'created_at': datetime.now(timezone.utc).isoformat()})
    store_chat_memory(user['user_id'], body.message, reply)
    return {'reply': reply, 'source': source}
