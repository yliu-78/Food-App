"""Slice 3, step 5: record_action, the impression in Main.handle_message, and the four
routes (feedback, save/unsave, view) plus GET /chats/{id}'s fresh user_state.

No Firestore: FakeChatRepo / FakeEventRepo keep everything in dicts and lists, and the
routes get them through app.dependency_overrides (the "swap in fakes" route that
deps.py describes). TestClient is used WITHOUT `with`, so lifespan (which would
create a real Firestore client) never runs.

Run from backend/:
    uv run pytest tests/unit/test_feedback_flow.py -v
"""
import asyncio
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from backend.app.agents.food_agent.agent import AgentReply, RecipeReply
from backend.app.auth import current_user
from backend.app.deps import get_events, get_repo
from backend.app.events import record_action
from backend.app.main import Main, app
from backend.app.models import (AllergenCheck, Chat, ChatMessage, Recipe, RecipeContent,
                                SendMessageRequest, StoredRecipe, TextContent)

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def make_recipe(recipe_id: str = "r1") -> StoredRecipe:
    recipe = Recipe(
        title="Thai green curry", summary="Quick.", cuisine_id="thai", servings=2,
        prep_minutes=10, cook_minutes=20, difficulty="easy", spice_level="medium",
        ingredients=[{"name": "tofu", "ingredient_id": "tofu"}],
        main_ingredient_ids=["tofu"], steps=[{"text": "Cook."}],
    )
    return StoredRecipe(id=recipe_id, chat_id="c1", recipe=recipe,
                        allergen_check=AllergenCheck(passed=True, checked_allergens=[]),
                        created_at=NOW)


class FakeChatRepo:
    """The ChatRepo methods Slice 3 uses, over a dict. get_recipe returns a COPY, like
    Firestore does, so a route can't pass by changing the stored object in place."""

    def __init__(self, *recipes: StoredRecipe):
        self.recipes = {r.id: r for r in recipes}
        self.state_writes = 0
        self.messages: list[ChatMessage] = []

    async def get_recipe(self, uid, recipe_id):
        r = self.recipes.get(recipe_id)
        return r.model_copy(deep=True) if r else None

    async def set_user_state(self, uid, recipe_id, state):
        self.state_writes += 1
        self.recipes[recipe_id] = self.recipes[recipe_id].model_copy(update={"user_state": state})

    async def get_chat(self, uid, chat_id):
        return Chat(id=chat_id, title="t", created_at=NOW, updated_at=NOW) if chat_id == "c1" else None

    async def list_messages(self, uid, chat_id):
        return [m.model_copy(deep=True) for m in self.messages]

    # used by Main.handle_message
    async def save_recipe(self, uid, recipe):
        self.recipes[recipe.id] = recipe

    async def add_message(self, uid, chat_id, role, content):
        return ChatMessage(id=f"m{len(self.messages)}", role=role, content=content, created_at=NOW)

    async def touch_chat(self, uid, chat_id, **kwargs):
        pass


class FakeEventRepo:
    def __init__(self):
        self.events = []
        self.features = None

    async def add_event(self, event):
        self.events.append(event)

    async def list_events(self, uid):
        return sorted((e for e in self.events if e.uid == uid), key=lambda e: e.ts)

    async def get_features(self, uid):
        return self.features

    async def put_features(self, features):
        self.features = features


# --- record_action -----------------------------------------------------------

def test_record_action_unknown_recipe_returns_none_and_logs_nothing():
    repo, events = FakeChatRepo(), FakeEventRepo()
    assert asyncio.run(record_action("u1", "nope", "save", repo, events)) is None
    assert events.events == []


def test_record_action_save_logs_event_writes_state_and_rebuilds():
    repo, events = FakeChatRepo(make_recipe()), FakeEventRepo()
    state = asyncio.run(record_action("u1", "r1", "save", repo, events))

    assert state.saved is True
    assert [e.type for e in events.events] == ["save"]
    assert repo.recipes["r1"].user_state == state
    assert events.features is not None and events.features.cuisine_scores["thai"] > 0


def test_record_action_repeat_save_logs_again_but_writes_nothing():
    repo, events = FakeChatRepo(make_recipe()), FakeEventRepo()
    first = asyncio.run(record_action("u1", "r1", "save", repo, events))
    rebuilt_at = events.features.rebuilt_at
    second = asyncio.run(record_action("u1", "r1", "save", repo, events))

    assert second == first  # same saved_at
    assert [e.type for e in events.events] == ["save", "save"]
    assert repo.state_writes == 1
    assert events.features.rebuilt_at == rebuilt_at  # no second rebuild


def test_record_action_swap_keeps_detail_in_context():
    repo, events = FakeChatRepo(make_recipe()), FakeEventRepo()
    asyncio.run(record_action("u1", "r1", "swap", repo, events, detail="tofu → paneer"))
    assert events.events[0].context == {"detail": "tofu → paneer"}
    assert repo.state_writes == 0


# --- impression in Main.handle_message ---------------------------------------

def test_generated_recipe_logs_an_impression():
    repo, events = FakeChatRepo(), FakeEventRepo()
    main = Main(repo=repo, events=events)

    async def fake_stream(uid, text, profile, request_id=None, chat_history="", chat_id=None):
        reply = AgentReply(content=RecipeReply(message="Here you go", recipe=make_recipe().recipe))
        yield {"reply": reply, "session": None, "trace": main.build_trace(None, uid, "req-9", 1, None)}

    main.stream_agent = fake_stream
    chat = Chat(id="c1", title="New session", created_at=NOW, updated_at=NOW)

    async def run():
        return [e.type async for e in main.handle_message("u1", chat, SendMessageRequest(text="curry"))]

    assert asyncio.run(run())[-1] == "done"
    [ev] = events.events
    assert (ev.type, ev.position, ev.request_id) == ("impression", 0, "req-9")
    assert ev.item_id in repo.recipes


# --- routes ------------------------------------------------------------------

@pytest.fixture
def api():
    repo, events = FakeChatRepo(make_recipe()), FakeEventRepo()
    app.dependency_overrides.update({current_user: lambda: "u1",
                                     get_repo: lambda: repo, get_events: lambda: events})
    yield TestClient(app), repo, events
    app.dependency_overrides.clear()


def test_save_unsave_and_feedback_routes_return_state(api):
    client, repo, events = api
    assert client.put("/recipes/r1/save").json()["saved"] is True
    assert client.post("/feedback", json={"item_id": "r1", "type": "thumbs_up"}).json()["rating"] == "up"
    assert client.delete("/recipes/r1/save").json()["saved"] is False
    assert [e.type for e in events.events] == ["save", "thumbs_up", "unsave"]


@pytest.mark.parametrize("method, path, body", [
    ("put", "/recipes/nope/save", None),
    ("delete", "/recipes/nope/save", None),
    ("post", "/feedback", {"item_id": "nope", "type": "cooked"}),
    ("get", "/recipes/nope", None),
])
def test_unknown_recipe_is_404(api, method, path, body):
    client, _, _ = api
    assert client.request(method, path, json=body).status_code == 404


def test_get_recipe_returns_it_and_logs_a_view(api):
    client, _, events = api
    r = client.get("/recipes/r1")
    assert r.status_code == 200 and r.json()["id"] == "r1"
    assert [e.type for e in events.events] == ["view"]


def test_get_chat_shows_current_user_state(api):
    client, repo, _ = api
    # The message holds the generation-time copy (not saved)...
    repo.messages = [ChatMessage(id="m1", role="assistant", created_at=NOW,
                                 content=RecipeContent(message="hi", recipe=make_recipe())),
                     ChatMessage(id="m2", role="user", created_at=NOW, content=TextContent(text="x"))]
    client.put("/recipes/r1/save")  # ...then the user saves it.
    msg = client.get("/chats/c1").json()["messages"][0]
    assert msg["content"]["recipe"]["user_state"]["saved"] is True
