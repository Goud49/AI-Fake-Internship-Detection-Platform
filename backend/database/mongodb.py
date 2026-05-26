from motor.motor_asyncio import AsyncIOMotorClient
from config import get_settings

settings = get_settings()

client = None
db = None

async def connect_db():
    global client, db
    if not settings.MONGO_URI:
        print("Skipping MongoDB connection because MONGO_URI is not set.")
        return

    client = AsyncIOMotorClient(settings.MONGO_URI)
    db = client[settings.DB_NAME]
    print(f"Connected to MongoDB Atlas — database: {settings.DB_NAME}")

async def close_db():
    global client
    if client:
        client.close()
        print("MongoDB connection closed.")

def get_db():
    return db