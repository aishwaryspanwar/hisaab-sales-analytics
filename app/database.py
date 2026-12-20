"""
database.py
-----------
Connects the application to MongoDB using PyMongo.

The connection URL and database name can be changed with the environment
variables MONGO_URL and DB_NAME. By default the app connects to a MongoDB
server running on this computer (localhost, port 27017).
"""

import os

from pymongo import MongoClient, ReturnDocument

MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "sales_analytics_db")

client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=5000)
db = client[DB_NAME]


def get_collection(name):
    """Return a collection from the database (users, products, customers, sales, counters)."""
    return db[name]


def next_id(name):
    """
    MongoDB does not have AUTO_INCREMENT like SQL.
    We keep one counter document per collection in the 'counters'
    collection and increase it by 1 every time a new record is added.
    """
    counter = db["counters"].find_one_and_update(
        {"_id": name},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return counter["seq"]


def create_indexes():
    """Indexes make searching faster and stop duplicate usernames / product codes."""
    db["users"].create_index("username", unique=True)
    db["products"].create_index("code", unique=True)
    db["products"].create_index("category")
    db["customers"].create_index("phone")
    db["sales"].create_index("date")
    db["sales"].create_index("invoice_no", unique=True)
    db["sales"].create_index("items.product_id")
