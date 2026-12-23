from datetime import datetime, timezone
from pathlib import Path
from user_tools import UserTools, append, rows
DATA = Path(__file__).parent / 'Data'
KNOWLEDGE = Path(__file__).parent / 'knowledge'

class AdminTools(UserTools):

    def pending_orders(self) -> str:
        found = [x['order_id'] for x in rows('orders.csv') if 'completed' not in x['status'].lower()]
        return 'Pending orders: ' + (', '.join(found) or 'none')

    def unshipped_orders(self) -> str:
        found = [x['order_id'] for x in rows('orders.csv') if 'shipped' not in x['status'].lower() and 'completed' not in x['status'].lower()]
        return 'Not shipped: ' + (', '.join(found) or 'none')

    def completed_today(self) -> str:
        today = datetime.now(timezone.utc).date().isoformat()
        return f"Completed today: {sum(('completed' in x['status'].lower() and x['updated_at'].startswith(today) for x in rows('orders.csv')))}"

    def notify_delayed_customers(self) -> str:
        delayed = [x for x in rows('orders.csv') if 'delay' in x['status'].lower()]
        for order in delayed:
            append('notifications.csv', {'user_id': order['user_id'], 'message': f"Update: {order['order_id']} is delayed. We are working on it.", 'created_at': datetime.now(timezone.utc).isoformat(), 'is_read': 'false'})
        return f'Notifications created for {len(delayed)} delayed customer(s).'

    def order_status_dashboard(self) -> str:
        data = rows('monitoring.csv')
        return 'Order monitoring: ' + ('; '.join((f"{x['order_id']} — {x['status']}" for x in data)) or 'no orders yet')

    def update_order_status(self, order_id: str, status: str) -> str:
        allowed = {'Shipping', 'Out of stock', 'Waiting for stock', 'Dispatch', 'Delivered'}
        if status not in allowed:
            return 'Invalid status. Use Shipping, Out of stock, Waiting for stock, Dispatch, or Delivered.'
        data = rows('monitoring.csv')
        record = next((x for x in data if x['order_id'] == order_id), None)
        if not record:
            return 'Order not found.'
        now = datetime.now(timezone.utc).isoformat()
        record['status'] = status
        record['updated_at'] = now
        with (DATA / 'monitoring.csv').open('w', encoding='utf-8', newline='') as f:
            import csv
            w = csv.DictWriter(f, fieldnames=['order_id', 'user_id', 'status', 'updated_at'])
            w.writeheader()
            w.writerows(data)
        append('notifications.csv', {'user_id': record['user_id'], 'message': f'Order {order_id}: {status}.', 'created_at': now, 'is_read': 'false'})
        return f'{order_id} updated to {status}; customer notified.'

    def list_knowledge_files(self) -> str:
        return 'RAG files: ' + (', '.join((p.name for p in KNOWLEDGE.glob('*.txt'))) or 'none')

    def save_knowledge_file(self, filename: str, content: str) -> str:
        path = KNOWLEDGE / Path(filename).name
        if path.suffix.lower() != '.txt' or path.name != filename:
            return 'Only a safe .txt filename is allowed.'
        path.write_text(content, encoding='utf-8')
        return f'{path.name} saved to RAG knowledge.'

    def delete_knowledge_file(self, filename: str) -> str:
        path = KNOWLEDGE / Path(filename).name
        if path.suffix.lower() != '.txt' or path.name != filename:
            return 'Only a safe .txt filename is allowed.'
        if not path.exists():
            return 'Knowledge file not found.'
        path.unlink()
        return f'{path.name} deleted from RAG knowledge.'

    def functions(self):
        return super().functions() + [self.pending_orders, self.unshipped_orders, self.completed_today, self.notify_delayed_customers, self.order_status_dashboard, self.update_order_status, self.list_knowledge_files, self.save_knowledge_file, self.delete_knowledge_file]

    def local_reply(self, message, context):
        msg = message.lower()
        if 'pending' in msg:
            return self.pending_orders()
        if "haven't been shipped" in msg or 'not shipped' in msg:
            return self.unshipped_orders()
        if 'completed today' in msg:
            return self.completed_today()
        if 'notify' in msg and 'delay' in msg:
            return self.notify_delayed_customers()
        if 'dashboard' in msg or 'monitor' in msg:
            return self.order_status_dashboard()
        return super().local_reply(message, context)
