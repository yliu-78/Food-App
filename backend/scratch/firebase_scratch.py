import asyncio
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv
from google.cloud import firestore
try:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")  # GOOGLE_CLOUD_PROJECT
except:
    load_dotenv("backend/.env")

# async def main():
#     db = firestore.AsyncClient()                     # project from env, database "(default)"
#     ref = db.collection("users").document("dev-user").collection("chats").document()  # .document() with no id = auto id
#     await ref.set({"title": "Test chat", "created_at": datetime.now(UTC)})
#     snap = await ref.get()
#     print(snap.id, snap.exists, snap.to_dict())

# asyncio.run(main())

db = firestore.AsyncClient()                     # project from env, database "(default)"
ref = db.collection("users").document("dev-user").collection("chats").document()  # .document() with no id = auto id
await ref.set({"title": "Test chat", "created_at": datetime.now(UTC)})
snap = await ref.get()
print(snap.id, snap.exists, snap.to_dict())






