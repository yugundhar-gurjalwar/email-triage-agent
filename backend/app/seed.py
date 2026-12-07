"""Invented demo data for a fictional industrial-supplies shop."""

ORDERS = [
    ("ORD-1001", "Asha Traders", "shipped", "2026-12-12", "50x M8 bolts, 10x safety gloves"),
    ("ORD-1002", "Rao Engineering", "delayed", "2026-12-20", "2x hydraulic jack"),
    ("ORD-1003", "Kumar Works", "delivered", "2026-12-01", "20x steel brackets"),
]
PRODUCTS = [
    ("SKU-HX-200", "Hex bolt M8 (box of 100)", 42, 18.5),
    ("SKU-GL-310", "Safety gloves, size L", 0, 6.0),
    ("SKU-HJ-900", "Hydraulic jack 2-ton", 7, 120.0),
]
KB = [
    ("KB-RET-001", "Return policy", "Unused items in original packaging can be returned within 30 days of delivery. Customers pay return shipping unless the item arrived damaged or wrong."),
    ("KB-WAR-001", "Warranty policy", "Hydraulic and power tools carry a 12 month warranty against manufacturing defects. Normal wear and misuse are not covered."),
    ("KB-SHP-001", "Shipping times", "Standard shipping takes 3 to 5 business days within India. Express shipping takes 1 to 2 business days. Delayed orders are updated in the order status page."),
    ("KB-PAY-001", "Payment terms", "Business customers can pay by bank transfer within 15 days of invoice. Card payments are charged at order time."),
]
EMAILS = [
    ("asha@example.com", "Where is my order?", "Hi, can you tell me the status of order ORD-1001? Thanks, Asha"),
    ("rao@example.com", "Order ORD-1002 late", "My order ORD-1002 was supposed to arrive already. What is going on?"),
    ("buyer@example.com", "Stock check", "Do you have SKU-HX-200 in stock? I need 40 boxes."),
    ("kumar@example.com", "Gloves availability", "Is SKU-GL-310 available? We need them this week."),
    ("shop@example.com", "Return question", "What is your return policy if the goods arrive damaged?"),
    ("eng@example.com", "Warranty on jack", "Does the hydraulic jack have a warranty and what does it cover?"),
    ("angry@example.com", "Unacceptable service", "This is the third time my shipment has gone wrong. I want a full refund and a manager call today."),
    ("new@example.com", "Order status", "Hello, where is my order? I placed it last week."),
]


def seed_if_empty(conn) -> None:
    if conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0]:
        return
    conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", ORDERS)
    conn.executemany("INSERT INTO products VALUES (?,?,?,?)", PRODUCTS)
    conn.executemany("INSERT INTO kb_articles VALUES (?,?,?)", KB)
    conn.executemany("INSERT INTO emails (sender, subject, body) VALUES (?,?,?)", EMAILS)
