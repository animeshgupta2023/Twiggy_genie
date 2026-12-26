from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from app.config import settings

_client: AsyncMongoClient | None = None
_db: AsyncDatabase | None = None


async def connect_db() -> None:
    global _client, _db
    _client = AsyncMongoClient(settings.mongo_uri)
    _db = _client[settings.db_name]
    await _db.command("ping")

    # Core catalog indexes (keep dataset string IDs unique)
    await _db["restaurants"].create_index("id", unique=True)
    await _db["restaurants"].create_index("city")
    await _db["dishes"].create_index("id", unique=True)
    await _db["dishes"].create_index("restaurant_id")

    # User, cart, confirmation, and order isolation indexes
    await _db["users"].create_index("id", unique=True)
    await _db["users"].create_index("email", unique=True, sparse=True)
    await _db["users"].create_index("expires_at", expireAfterSeconds=0)
    await _db["carts"].create_index("user_id", unique=True)
    await _db["confirmations"].create_index("confirmation_id", unique=True)
    await _db["confirmations"].create_index("expires_at", expireAfterSeconds=0)
    await _db["confirmations"].create_index([("user_id", 1), ("used", 1)])
    await _db["orders"].create_index("id", unique=True)
    await _db["orders"].create_index("user_id")
    await _db["orders"].create_index([("user_id", 1), ("created_at", -1)])


async def close_db() -> None:
    global _client
    if _client is not None:
        await _client.close()


def get_db() -> AsyncDatabase:
    if _db is None:
        raise RuntimeError("Database is not initialized. Call connect_db() first.")
    return _db