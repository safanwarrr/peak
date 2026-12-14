"""MongoDB connection helper."""
from pymongo import MongoClient
import config


def get_db():
    if not config.MONGODB_URI or "USER:PASSWORD" in config.MONGODB_URI:
        raise SystemExit("MONGODB_URI is missing: copy .env.example to .env and fill it in.")
    client = MongoClient(config.MONGODB_URI, serverSelectionTimeoutMS=8000)
    client.admin.command("ping")
    return client[config.MONGODB_DB]
