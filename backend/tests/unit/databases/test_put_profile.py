"""ProfileRepo.put_profile (slice2-profile.md, Part 1). Offline: a fake Firestore.

Run from backend/:
    uv run pytest tests/unit/databases/test_put_profile.py -v
"""
import copy
from datetime import UTC, datetime

import pytest

from backend.app.databases.firebase import ProfileRepo
from backend.app.models.profile import ProfileUpdate


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeClient:
    """Only what put_profile/get_profile use: collection().document().get()/set()."""

    def __init__(self):
        self.docs: dict[str, dict] = {}  # "users/u1" -> stored fields

    def collection(self, name):
        return FakeCollection(self, name)


class FakeCollection:
    def __init__(self, client, path):
        self.client, self.path = client, path

    def document(self, doc_id):
        return FakeDoc(self.client, f"{self.path}/{doc_id}")


class FakeDoc:
    def __init__(self, client, path):
        self.client, self.path = client, path

    async def get(self):
        return FakeSnap(self.client.docs.get(self.path))

    async def set(self, data):  # no merge: replaces all fields, like Firestore
        self.client.docs[self.path] = copy.deepcopy(data)


class FakeSnap:
    def __init__(self, data):
        self.exists, self._data = data is not None, data

    def to_dict(self):
        return copy.deepcopy(self._data)


@pytest.fixture
def db():
    return FakeClient()


@pytest.fixture
def repo(db):
    return ProfileRepo(db)


def update(**fields) -> ProfileUpdate:
    body = {"hard": {"allergens": ["peanuts"], "dietary_rules": ["vegetarian"]}} | fields
    return ProfileUpdate.model_validate(body)


@pytest.mark.anyio
async def test_first_put_stores_the_editable_fields(repo, db):
    before = datetime.now(UTC)
    saved = await repo.put_profile("u1", update(
        display_name="Sam", about_me="Love lemons",
        soft={"cuisines": {"italian": 0.5}}, practical={"household_size": 2},
    ))

    doc = db.docs["users/u1"]
    assert doc["display_name"] == "Sam"
    assert doc["about_me"] == "Love lemons"
    assert doc["hard"]["allergens"] == ["peanuts"]
    assert doc["soft"]["cuisines"] == {"italian": 0.5}
    assert doc["practical"]["household_size"] == 2
    assert before <= saved.created_at == saved.updated_at
    assert await repo.get_profile("u1") == saved


@pytest.mark.anyio
async def test_stored_doc_has_schema_version(repo, db):
    await repo.put_profile("u1", update())

    assert db.docs["users/u1"]["schema_version"] == 1


@pytest.mark.anyio
async def test_second_put_replaces_the_editable_fields(repo, db):
    await repo.put_profile("u1", update(about_me="old", practical={"household_size": 2}))
    saved = await repo.put_profile("u1", update(
        hard={"allergens": ["sesame"], "dietary_rules": []}, about_me="new",
    ))

    assert saved.hard.allergens == ["sesame"]
    assert saved.about_me == "new"
    assert saved.practical.household_size is None  # replaced, not merged
    assert db.docs["users/u1"]["hard"]["allergens"] == ["sesame"]
