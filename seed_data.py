"""
seed_data.py
------------
Fills the MongoDB database with sample data for a small general store
("Sharma General Store") so that the reports and forecasts have something
to show:

  * 2 user accounts      admin / admin123   and   staff / staff123
  * 30 products in 7 categories
  * 40 customers
  * about 12 months of bills, with real-life patterns:
      - more sales on weekends
      - cold drinks and ice cream sell more in summer
      - stationery sells more when schools open (April, June-July)
      - snacks and sweets sell more around Diwali (October-November)
      - some products slowly grow in popularity, some slowly fall

Run:  python seed_data.py
WARNING: this deletes all existing data in the database first.
"""

import math
import random
from datetime import date, datetime, timedelta

from app.database import create_indexes, db
from app.utils import hash_password

random.seed(42)

# code, name, category, unit, cost, price, base daily demand, yearly trend
PRODUCTS = [
    ("GR-001", "Basmati Rice 5kg", "Groceries", "pack", 480, 560, 1.4, 0.10),
    ("GR-002", "Wheat Atta 10kg", "Groceries", "pack", 390, 450, 2.0, 0.05),
    ("GR-003", "Toor Dal 1kg", "Groceries", "pack", 135, 160, 2.2, 0.00),
    ("GR-004", "Sugar 1kg", "Groceries", "kg", 42, 50, 3.0, -0.05),
    ("GR-005", "Mustard Oil 1L", "Groceries", "bottle", 150, 175, 1.8, 0.08),
    ("GR-006", "Iodised Salt 1kg", "Groceries", "pack", 22, 28, 2.5, 0.00),
    ("BV-001", "Cola 750ml", "Beverages", "bottle", 32, 40, 3.0, 0.15),
    ("BV-002", "Mango Drink 600ml", "Beverages", "bottle", 30, 38, 2.4, 0.25),
    ("BV-003", "Packaged Water 1L", "Beverages", "bottle", 14, 20, 5.0, 0.10),
    ("BV-004", "Tea Leaves 250g", "Beverages", "pack", 110, 135, 2.0, 0.00),
    ("BV-005", "Instant Coffee 50g", "Beverages", "pack", 140, 170, 0.9, 0.35),
    ("SN-001", "Potato Chips 52g", "Snacks", "pack", 16, 20, 6.0, 0.05),
    ("SN-002", "Namkeen Bhujia 200g", "Snacks", "pack", 42, 55, 3.0, 0.00),
    ("SN-003", "Cream Biscuits 120g", "Snacks", "pack", 24, 30, 5.0, -0.10),
    ("SN-004", "Chocolate Bar 40g", "Snacks", "pcs", 32, 40, 3.5, 0.20),
    ("SN-005", "Instant Noodles 70g", "Snacks", "pack", 12, 15, 7.0, 0.05),
    ("DR-001", "Toned Milk 500ml", "Dairy", "pack", 26, 30, 9.0, 0.00),
    ("DR-002", "Curd 400g", "Dairy", "pack", 32, 40, 3.0, 0.05),
    ("DR-003", "Paneer 200g", "Dairy", "pack", 72, 90, 1.6, 0.15),
    ("DR-004", "Ice Cream Cup 100ml", "Dairy", "pcs", 22, 30, 3.0, 0.10),
    ("PC-001", "Bath Soap 100g", "Personal Care", "pcs", 30, 38, 2.6, -0.05),
    ("PC-002", "Shampoo Sachet Strip", "Personal Care", "pack", 18, 24, 2.0, -0.20),
    ("PC-003", "Toothpaste 150g", "Personal Care", "pcs", 88, 105, 1.4, 0.00),
    ("PC-004", "Hand Wash 200ml", "Personal Care", "bottle", 85, 99, 0.8, 0.30),
    ("HH-001", "Detergent Powder 1kg", "Household", "pack", 95, 115, 1.5, 0.00),
    ("HH-002", "Dishwash Bar 200g", "Household", "pcs", 18, 22, 2.5, -0.10),
    ("HH-003", "Floor Cleaner 1L", "Household", "bottle", 160, 195, 0.7, 0.20),
    ("ST-001", "Notebook 172 pages", "Stationery", "pcs", 38, 50, 2.0, 0.00),
    ("ST-002", "Ball Pen (pack of 5)", "Stationery", "pack", 35, 50, 1.5, 0.05),
    ("ST-003", "Geometry Box", "Stationery", "box", 75, 99, 0.3, 0.00),
]

# how much each category sells in each month (1.0 = normal)
SEASON = {
    "Beverages":     [0.7, 0.8, 1.0, 1.4, 1.7, 1.6, 1.1, 1.0, 1.0, 0.9, 0.8, 0.7],
    "Dairy":         [0.9, 0.9, 1.0, 1.2, 1.4, 1.3, 1.0, 1.0, 1.0, 1.0, 0.9, 0.9],
    "Snacks":        [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.1, 1.5, 1.4, 1.1],
    "Stationery":    [0.6, 0.7, 1.2, 1.8, 0.8, 1.6, 1.5, 0.8, 0.7, 0.6, 0.6, 0.6],
    "Groceries":     [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.2, 1.2, 1.0],
    "Personal Care": [1.0] * 12,
    "Household":     [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.4, 1.2, 1.0],
}
# ice cream behaves more strongly with summer than other dairy
ICE_CREAM = [0.4, 0.5, 0.9, 1.7, 2.3, 2.1, 1.2, 1.0, 0.9, 0.7, 0.5, 0.4]

FIRST = ["Aarav", "Priya", "Rohit", "Neha", "Amit", "Sneha", "Vikas", "Pooja", "Rahul", "Anjali", "Suresh",
         "Kavita", "Manoj", "Ritu", "Deepak", "Sunita", "Arjun", "Meena", "Karan", "Nisha"]
LAST = ["Sharma", "Verma", "Gupta", "Singh", "Yadav", "Jain", "Agarwal", "Mishra", "Chauhan", "Kumar"]
CITIES = ["Delhi", "Delhi", "Delhi", "Noida", "Ghaziabad", "Gurugram"]


def demand_rate(prod, day, start):
    code, name, category, unit, cost, price, base, trend = prod
    m = day.month - 1
    season = ICE_CREAM[m] if code == "DR-004" else SEASON[category][m]
    progress = (day - start).days / 365  # 0 at start, 1 after a year
    growth = 1 + trend * progress
    weekend = 1.35 if day.weekday() >= 5 else 1.0
    return base * season * growth * weekend


def poisson(lam):
    """Random whole number with average `lam` (Knuth's method)."""
    if lam <= 0:
        return 0
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= random.random()
        if p <= limit:
            return k
        k += 1


def main():
    print("Connecting to MongoDB ...")
    for name in ["users", "products", "customers", "sales", "counters"]:
        db[name].drop()

    db["users"].insert_many([
        {"_id": 1, "name": "Ramesh Sharma (Owner)", "username": "admin",
         "password": hash_password("admin123"), "role": "admin", "active": True},
        {"_id": 2, "name": "Sonu (Counter Staff)", "username": "staff",
         "password": hash_password("staff123"), "role": "staff", "active": True},
    ])

    end = date.today()
    start = end - timedelta(days=364)

    products = []
    for i, p in enumerate(PRODUCTS, start=1):
        code, name, category, unit, cost, price, base, trend = p
        products.append({"_id": i, "code": code, "name": name, "category": category, "unit": unit,
                         "cost_price": float(cost), "selling_price": float(price),
                         "stock": 0, "reorder_level": max(5, round(base * 7))})
    db["products"].insert_many(products)

    customers, used_phones = [], set()
    for i in range(1, 41):
        phone = str(random.choice([9, 8, 7])) + "".join(random.choice("0123456789") for _ in range(9))
        while phone in used_phones:
            phone = phone[:-1] + random.choice("0123456789")
        used_phones.add(phone)
        first, last = random.choice(FIRST), random.choice(LAST)
        customers.append({"_id": i, "name": f"{first} {last}", "phone": phone,
                          "email": f"{first.lower()}.{last.lower()}{i}@example.com" if i % 3 else "",
                          "city": random.choice(CITIES),
                          "joined": datetime.combine(start + timedelta(days=random.randint(0, 200)),
                                                     datetime.min.time())})
    db["customers"].insert_many(customers)

    print("Creating one year of bills (this takes a few seconds) ...")
    bills, sale_id = [], 0
    day = start
    while day <= end:
        # units of each product the shop sells today
        units = {idx: poisson(demand_rate(p, day, start)) for idx, p in enumerate(PRODUCTS)}
        pool = [idx for idx, u in units.items() for _ in range(u)]
        random.shuffle(pool)
        # split the day's units into bills of 1-6 units each
        while pool:
            size = min(len(pool), random.randint(1, 6))
            basket, pool = pool[:size], pool[size:]
            counts = {}
            for idx in basket:
                counts[idx] = counts.get(idx, 0) + 1
            items, subtotal, profit = [], 0.0, 0.0
            for idx, qty in counts.items():
                p = products[idx]
                amount = qty * p["selling_price"]
                items.append({"product_id": p["_id"], "code": p["code"], "name": p["name"],
                              "category": p["category"], "unit": p["unit"], "qty": qty,
                              "price": p["selling_price"], "cost": p["cost_price"], "amount": amount})
                subtotal += amount
                profit += qty * (p["selling_price"] - p["cost_price"])
            discount = round(subtotal * 0.05) if subtotal > 1200 and random.random() < 0.5 else 0
            cust = random.choice(customers) if random.random() < 0.45 else None
            sale_id += 1
            bills.append({
                "_id": sale_id, "invoice_no": f"INV-{sale_id:05d}",
                "date": datetime(day.year, day.month, day.day),
                "customer_id": cust["_id"] if cust else None,
                "customer_name": cust["name"] if cust else "Walk-in customer",
                "items": items, "subtotal": subtotal, "discount": float(discount),
                "total": subtotal - discount, "profit": profit - discount,
                "payment_mode": random.choices(["Cash", "UPI", "Card"], [0.35, 0.55, 0.10])[0],
                "created_by": random.choice(["admin", "staff"]),
            })
        day += timedelta(days=1)
    db["sales"].insert_many(bills)

    # stock in hand today: most products have about 5-8 weeks of stock, a few are running low
    for idx, p in enumerate(PRODUCTS):
        weekly = p[6] * 7
        stock = round(weekly * random.uniform(0.3, 0.9)) if idx % 5 == 0 else round(weekly * random.uniform(5.5, 8))
        db["products"].update_one({"_id": idx + 1}, {"$set": {"stock": stock}})

    db["counters"].insert_many([
        {"_id": "users", "seq": 2},
        {"_id": "products", "seq": len(products)},
        {"_id": "customers", "seq": len(customers)},
        {"_id": "sales", "seq": sale_id},
    ])
    create_indexes()
    print(f"Done. {len(products)} products, {len(customers)} customers, {sale_id} bills.")
    print("Log in with  admin / admin123  or  staff / staff123")


if __name__ == "__main__":
    main()
