from inspect import signature
import logging
import re
from functools import wraps

from sqlalchemy import select

import database as d
import escalations


USER_READ = {"recommend_products", "track_order"}
USER_WRITE = {"add_to_cart", "follow_up", "request_refund"}
ADMIN_READ = {
    "pending_orders",
    "unshipped_orders",
    "completed_today",
    "order_status_dashboard",
    "list_knowledge_files",
}
ADMIN_WRITE = {"notify_delayed_customers", "update_order_status"}


def audited(fn):
    spec = signature(fn)

    @wraps(fn)
    def run(self, *args, **kwargs):
        outcome = "error"
        try:
            name = fn.__name__
            role = d.rows(
                select(d.accounts.c.role).where(d.accounts.c.user_id == self.user_id)
            )
            allowed = USER_READ | USER_WRITE
            if role and role[0]["role"] == "admin":
                allowed |= ADMIN_READ | ADMIN_WRITE
            if (
                not role
                or role[0]["role"] not in {"user", "admin"}
                or name not in allowed
            ):
                outcome = "denied"
                return "Access denied."
            outcome = "invalid"
            try:
                bound = spec.bind(self, *args, **kwargs)
            except TypeError:
                return "Invalid arguments."
            for key, value in bound.arguments.items():
                if key == "self":
                    continue
                if (
                    not isinstance(value, str)
                    or not value.strip()
                    or len(value) > 4000
                    or "\x00" in value
                ):
                    return "Invalid arguments."
                if key == "order_id" and not re.fullmatch(
                    r"ORD[0-9]{1,32}", value, re.I
                ):
                    return "Invalid order ID."
            outcome = "error"
            result = fn(self, *args, **kwargs)
            if not isinstance(result, str) or not result.strip() or len(result) > 16000:
                raise ValueError("Invalid result")
            outcome = "denied" if result.startswith("Order not found") else "ok"
            return result
        except Exception as exc:
            logging.warning("Tool %s failed: %s", fn.__name__, type(exc).__name__)
            return (
                "Unable to complete that action. Check its status before trying again."
            )
        finally:
            try:
                with d.transaction() as db:
                    db.execute(
                        d.audit.insert().values(
                            user_id=self.user_id,
                            tool=fn.__name__,
                            outcome=outcome,
                            created_at=d.now(),
                        )
                    )
            except Exception:
                logging.error("Tool audit unavailable")

    return run


class UserTools:
    def __init__(self, user_id):
        self.user_id = user_id

    cart_action = None

    def last_turn(self):
        m = d.memory
        rows = d.rows(
            select(m.c.assistant_reply, m.c.user_message)
            .where(m.c.user_id == self.user_id)
            .order_by(m.c.id.desc())
            .limit(1)
        )
        return rows[0] if rows else {}

    @staticmethod
    def name_tokens(text):
        text = re.sub(
            r"\b(i phone|one plus|mac book|air pods|i pad|red mi)\b",
            lambda m: m[0].replace(" ", ""),
            text.casefold(),
        )
        return set(re.findall(r"[a-z]+|\d+", text))

    def shopping_command(self, message):
        text = message.lower()
        if re.search(
            r"\b(pay|paying|payments?|checkout|check out|place (?:my |the |an )?order|buy now|purchase now|order (?:kar|kr|karo)|paise (?:bhej|de)|upi|bhugtan)\b",
            text,
        ):
            return (
                "For your security, I can't make payments or place orders. "
                "Please review your cart and complete checkout yourself. Thank you!"
            )
        action = re.search(r"\b(add|daal|dal|daalo|dalo|put|rakho|jodo|jod)\b", text)
        cart = re.search(r"\b(cart|basket|bag)\b", text)
        if not action or not (cart or re.search(r"\badd\b", text)):
            previous = self.last_turn().get("assistant_reply", "")
            if not previous.startswith("Which product should I add?") or "?" in text:
                return None
            # Accept a bare product name immediately after a clarification.
            if not any(
                self.name_tokens(text)
                <= self.name_tokens(p["product_name"] + " " + p["brand"])
                for p in d.catalog()
            ):
                return None
        if re.search(
            r"\b(not|don'?t|never|mat|nahi|remove|how|kaise|without|cancel)\b", text
        ):
            return "No changes made to your cart."
        return self.add_to_cart(text)

    @audited
    def add_to_cart(self, text: str) -> str:
        """Prepare one catalog item for the signed-in browser's local cart."""
        catalog = d.catalog()
        ignored = set(
            "please pls plz can could would you add to into in the my cart basket bag me mein mai main kar kr karo do de dena dijie dijiye kare kardo krdo kijiye karna hai daal dal daalo dalo put rakho jodo jod ye yeh is ise isko ko wala product item this that it for mujhe mera mere meri ek a an want i kindly now".split()
        )
        terms = self.name_tokens(text) - ignored
        if terms:
            matches = [
                p
                for p in catalog
                if terms == self.name_tokens(p["product_id"])
                or terms <= self.name_tokens(p["product_name"] + " " + p["brand"])
            ]
        else:
            context = " ".join(self.last_turn().values()).casefold()
            matches = [
                p
                for p in catalog
                if p["product_name"].casefold() in context
                or p["product_id"].lower() in re.findall(r"\w+", context)
            ]
        if len(matches) != 1:
            choices = "\n".join(f"- {p['product_name']}" for p in matches[:6])
            return "Which product should I add? Just reply with its name or model." + (
                "\n\n" + choices if choices else " For example, **iPhone 17**."
            )
        product = matches[0]
        if product["stock_quantity"] < 1:
            return "This item is currently out of stock. Your cart hasn't changed."
        self.cart_action = dict(
            product_id=product["product_id"], stock=product["stock_quantity"]
        )
        return f"Added **{product['product_name']}** to your cart. You can check it in **Cart**."

    @audited
    def recommend_products(self, preference: str) -> str:
        """Find matching products from the active catalog."""
        products = d.catalog()
        words = preference.lower().split()
        matches = [
            p
            for p in products
            if any(
                word
                in (p["product_name"] + p["description"] + p["category_id"]).lower()
                for word in words
            )
        ]
        return "Recommended: " + ", ".join(
            p["product_name"] for p in (matches or products)[:3]
        )

    def _order(self, db, oid):
        m = d.monitoring
        return (
            db.execute(
                select(m)
                .where(m.c.order_id == oid.upper(), m.c.user_id == self.user_id)
                .with_for_update()
            )
            .mappings()
            .first()
        )

    @audited
    def track_order(self, order_id: str) -> str:
        """Get the authenticated user's current shipment status."""
        with d.transaction() as db:
            order = self._order(db, order_id)
            if not order:
                return "Order not found for your account."
            return f"Order {order['order_id']} status: {order['status']}. Last updated: {order['updated_at']}."

    @audited
    def follow_up(self, order_id: str) -> str:
        with d.transaction() as db:
            order = self._order(db, order_id)
            if not order:
                return "Order not found for your account."
            oid = order["order_id"]
            w = d.watchers
            if not db.scalar(
                select(w.c.order_id).where(
                    w.c.order_id == oid, w.c.user_id == self.user_id
                )
            ):
                db.execute(
                    w.insert().values(
                        user_id=self.user_id,
                        order_id=oid,
                        last_status=order["status"],
                        created_at=d.now(),
                        updated_at=d.now(),
                    )
                )
            return f"I am following order {oid}. Current status is {order['status']}. I will notify you when it changes."

    @audited
    def request_refund(self, order_id: str, reason: str = "Refund requested") -> str:
        with d.transaction() as db:
            o = d.orders
            oid = db.scalar(
                select(o.c.order_id)
                .where(o.c.order_id == order_id.upper(), o.c.user_id == self.user_id)
                .with_for_update()
            )
            if not oid:
                return "Order not found for your account."
            e = d.escalations
            prior = db.scalar(
                select(e.c.status)
                .where(
                    e.c.user_id == self.user_id,
                    e.c.refund_order == oid,
                    e.c.status.in_(["open", "approved", "rejected"]),
                )
                .order_by(e.c.id.desc())
                .limit(1)
            )
            if prior:
                return f"Your refund request is already {prior}."
            db.execute(
                e.insert().values(
                    user_id=self.user_id,
                    refund_order=oid,
                    message=f"Refund request for {oid}: {reason[:1000]}",
                    status="open",
                    created_at=d.now(),
                )
            )
        escalations.sync()
        return f"Your refund request for {oid} has been sent to our support team."

    def functions(self):
        # The model never receives write capabilities.
        return [self.recommend_products, self.track_order]

    def command(self, message):
        prompt = "Please send the order ID (e.g. ORD123) to submit your refund request."
        text = message.strip()
        if re.fullmatch(
            r"(?:i (?:want|need) (?:a )?|mujhe |please )?(?:refund|money back|paise wapas)(?: chahiye| kar do)?[.!]?",
            text,
            re.I,
        ):
            return prompt
        if (
            re.fullmatch(r"ORD[0-9]{1,32}", text, re.I)
            and self.last_turn().get("assistant_reply") == prompt
        ):
            return self.request_refund(text)
        refund = re.fullmatch(
            r"(?:please |mujhe |i (?:want|need) (?:a )?)?(?:refund|money back|paise wapas)(?: (?:for|on))?(?: my)?(?: order)?[ :#]+(ORD[0-9]{1,32})(?: ka refund| kar do| chahiye)?[.!]?(?:\s*[-:]\s*(.{1,900}))?"
            r"|(?:please |mujhe |order )?(ORD[0-9]{1,32})(?: ka| ke liye)? refund(?: chahiye| kar do| kardo| please)?[.!]?",
            text,
            re.I,
        )
        if refund:
            return self.request_refund(
                refund[1] or refund[3], refund[2] or "Refund requested"
            )
        match = re.fullmatch(
            r"(?:please )?(?:i (?:want|need) (?:a )?)?(?:request (?:a )?)?(refund|follow[ -]up|notify me|update me|track)(?: (?:for|on|about))?(?: my)?(?: order)? (ORD\d+)[.!]?",
            message.strip(),
            re.I,
        )
        if match:
            action, oid = match.groups()
            if action.lower() == "refund":
                return self.request_refund(oid, message)
            if action.lower() == "track":
                return self.track_order(oid)
            return self.follow_up(oid)
        if re.search(
            r"\b(policy|eligible|eligibility|how long|when|rules)\b", message, re.I
        ) and re.search(r"refund|money back", message, re.I):
            return None
        if re.search(
            r"\b(refund|money back|notify me|follow[ -]up|update me)\b", message, re.I
        ):
            return 'No action taken. To submit a request, type "refund ORD123" or "notify me ORD123" with your order ID.'
        if re.search(r"\b(track|order status|where is my order)\b", message, re.I):
            oid = re.search(r"\bORD\d+\b", message, re.I)
            return (
                self.track_order(oid.group()) if oid else "Please share your order ID."
            )

    def local_reply(self, message, context):
        if re.search("complaint|return|paise|policy|refund|money back", message, re.I):
            return context
        if re.search(r"\b(human|agent)\b", message, re.I):
            return "For refund support, type refund followed by your order ID."
        return self.recommend_products(message) + "\n\n" + context
