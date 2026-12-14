"""Watch put_profile write to real Firestore, one call at a time.

Terminal (from backend/):   uv run python scratch/try_put_profile.py
Interactive window:         "Run All Cells", then type  await main()
                            (edit firebase.py, save, `await main()` again: autoreload picks it up)

Uses users/put-profile-test, never your dev-user, and deletes it at the end
(await main(keep=True) leaves it there to look at in the Firestore console).
"""
# %%
import asyncio
import sys
from pathlib import Path
from pprint import pprint

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND.parent))  # so `backend.app...` imports resolve
load_dotenv(BACKEND / ".env")

try:  # interactive window only: reload your code after each save
    from IPython import get_ipython

    if shell := get_ipython():
        shell.run_line_magic("load_ext", "autoreload")
        shell.run_line_magic("autoreload", "2")
except ImportError:
    pass

from google.cloud import firestore

from backend.app.databases.firebase import ProfileRepo
from backend.app.models.profile import ProfileUpdate

UID = "put-profile-test"

# %% edit these and re-run
FIRST = {
    "hard": {"allergens": ["peanuts"], "dietary_rules": ["vegetarian"]},
    "about_me": "Love lemons",
}
SECOND = {
    "hard": {"allergens": ["sesame"], "dietary_rules": []},
    "about_me": "Gone off lemons",
}


# %%
async def main(keep: bool = False):
    client = firestore.AsyncClient()
    repo = ProfileRepo(client)
    doc = client.collection("users").document(UID)
    try:
        await doc.delete()  # start clean
        for label, body in [("FIRST", FIRST), ("SECOND", SECOND)]:
            print(f"\n=== {label} put_profile ===")
            returned = await repo.put_profile(UID, ProfileUpdate.model_validate(body))
            print("returned:")
            pprint(returned.model_dump(), sort_dicts=False)
            print("stored in Firestore:")
            pprint((await doc.get()).to_dict())
    finally:
        if not keep:
            await doc.delete()
        client.close()


# %%
if __name__ == "__main__":
    try:
        asyncio.get_running_loop()  # interactive window already has one
    except RuntimeError:
        asyncio.run(main())
    else:
        print("Ready: type  await main()")
