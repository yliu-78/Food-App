"""Firestore access. The only module that knows collection paths.

Layout (HANDOFF §5):
    users/{uid}/chats/{chat_id}                    Chat (without `id`: the doc id is the id)
    users/{uid}/chats/{chat_id}/messages/{msg_id}  ChatMessage (without `id`)
    users/{uid}/recipes/{recipe_id}                StoredRecipe (without `id`)
    users/{uid}/events/{event_id}                  Event (append-only; `uid` also kept as a field)
    users/{uid}/runs/{request_id}                  AgentTrace (Slice 5, step 3)
    user_features/{uid}                            UserFeatures
    usage/{uid}_{yyyymmdd}                         {uid, count}: messages sent that UTC day (Slice 5)
"""
import uuid
from datetime import UTC, datetime

from google.cloud import firestore

from backend.app.models.profile import UserProfile, ProfileUpdate
from backend.app.models.memory import MemoryEntry, MAX_MEMORIES
from backend.app.models import (Chat, ChatMessage, Event, MessageContent, RecipeUserState,
                                StoredRecipe, UserFeatures)
from backend.app.models.profile import UsageInfo
from backend.app.models.trace import AgentTrace


class ChatRepo:
    def __init__(self, client: firestore.AsyncClient):
        self.db = client

    # --- paths (references only, no network) ---
    def _chats(self, uid: str):
        return self.db.collection("users").document(uid).collection("chats")

    def _messages(self, uid: str, chat_id: str):
        return self._chats(uid).document(chat_id).collection("messages")

    def _recipes(self, uid: str):
        return self.db.collection("users").document(uid).collection("recipes")

    # --- chats ---
    async def create_chat(self, uid: str) -> Chat:
        now = datetime.now(UTC)
        chat = Chat(id=uuid.uuid4().hex, title="New session", created_at=now, updated_at=now)
        await self._chats(uid).document(chat.id).set(chat.model_dump(exclude={"id"}))
        return chat

    async def get_chat(self, uid: str, chat_id: str) -> Chat | None:
        snap = await self._chats(uid).document(chat_id).get()
        return Chat(id=snap.id, **snap.to_dict()) if snap.exists else None

    async def list_chats(self, uid: str) -> list[Chat]:
        """All of the user's chats, newest activity first (Slice 4, step 5).

        Same shape as list_messages: a query on `self._chats(uid)` ordered by
        `updated_at`, newest first (`direction=firestore.Query.DESCENDING`), turned
        into `Chat(id=d.id, **d.to_dict())` per document. Used by the export (and by
        GET /chats for the sidebar whenever that's picked up).
        """
        query = self._chats(uid=uid).order_by("updated_at", direction=firestore.Query.DESCENDING)
        return [Chat(id=d.id, **d.to_dict()) async for d in query.stream()]

    async def clear_chat(self, uid: str, chat_id: str) -> Chat:
        """Empty a chat but keep it (Slice 4, step 3). Returns the updated Chat.

        1. Recipes from this chat: query `self._recipes(uid)` with
           `.where(filter=firestore.FieldFilter("chat_id", "==", chat_id))` and
           `async for d in query.stream()`. For each, `StoredRecipe(id=d.id, **d.to_dict())`:
             saved (`.user_state.saved`) → `await d.reference.update({"chat_id": None})`
                                           (it stays on the Saved page; its chat is gone)
             not saved                   → `await d.reference.delete()`
        2. Messages: `await self.db.recursive_delete(self._messages(uid, chat_id))`.
           Firestore has no "delete this collection" call; recursive_delete is the
           library's helper that deletes every document in it (in batches).
        3. The chat doc: `.update({"recipe_count": 0, "updated_at": now})`.
        4. `return await self.get_chat(uid, chat_id)`.
        Events are NOT touched: their item_features snapshot means learned tastes
        survive the recipe being deleted.
        """
        # 1. Recipes. They live in users/{uid}/recipes (not under the chat), so we
        #    find this chat's ones with a query on the chat_id field.
        query = self._recipes(uid).where(
            filter=firestore.FieldFilter("chat_id", "==", chat_id))
        async for d in query.stream():
            # d is a DocumentSnapshot (a read-only copy of the data);
            # d.reference is its DocumentReference (the address, which can write).
            recipe = StoredRecipe(id=d.id, **d.to_dict())
            if recipe.user_state.saved:
                await d.reference.update({"chat_id": None})   # only this field changes
            else:
                await d.reference.delete()

        # 2. Messages: deletes every doc in users/{uid}/chats/{chat_id}/messages.
        #    The chat doc itself is the parent, not part of this collection, so it stays.
        await self.db.recursive_delete(self._messages(uid, chat_id))

        # 3. Reset the counter; bumping updated_at moves the chat to the top of the sidebar.
        await self._chats(uid).document(chat_id).update(
            {"recipe_count": 0, "updated_at": datetime.now(UTC)})

        # 4. Read it back so the response is exactly what's stored.
        return await self.get_chat(uid, chat_id)

    async def touch_chat(self, uid: str, chat_id: str, *, title: str | None = None,
                         new_recipe: bool = False) -> None:
        """Bump updated_at (sidebar order), optionally set the title and count a recipe."""
        changes: dict = {"updated_at": datetime.now(UTC)}
        if title is not None:
            changes["title"] = title
        if new_recipe:
            changes["recipe_count"] = firestore.Increment(1)  # done on the server, safe if two requests race
        await self._chats(uid).document(chat_id).update(changes)

    # --- messages ---
    async def add_message(self, uid: str, chat_id: str, role: str,
                          content: MessageContent) -> ChatMessage:
        msg = ChatMessage(id=uuid.uuid4().hex, role=role, content=content,
                          created_at=datetime.now(UTC))
        await self._messages(uid, chat_id).document(msg.id).set(msg.model_dump(exclude={"id"}))
        return msg

    async def list_messages(self, uid: str, chat_id: str) -> list[ChatMessage]:
        query = self._messages(uid, chat_id).order_by("created_at")
        return [ChatMessage(id=d.id, **d.to_dict()) async for d in query.stream()]

    # --- recipes ---
    async def save_recipe(self, uid: str, recipe: StoredRecipe) -> None:
        await self._recipes(uid).document(recipe.id).set(recipe.model_dump(exclude={"id"}))

    async def get_recipe(self, uid: str, recipe_id: str) -> StoredRecipe | None:
        """One recipe, or None if users/{uid}/recipes/{recipe_id} doesn't exist (Slice 3, step 2).

        Same shape as get_chat: `.get()` the document; if `snap.exists`, rebuild it
        with `StoredRecipe(id=snap.id, **snap.to_dict())` (the id isn't stored in the
        fields, it IS the document id). Because the path contains the uid, another
        user's recipe id also gives None, and the route turns that into a 404.
        """
        snap = await self._recipes(uid).document(recipe_id).get()
        return StoredRecipe(id=snap.id, **snap.to_dict()) if snap.exists else None

    async def list_recipes(self, uid: str, saved: bool | None = None,
                           limit: int | None = None) -> list[StoredRecipe]:
        """The user's recipes, newest first (Slice 4, step 1).

        saved=None (Home's "Recent recipes", the export): order `self._recipes(uid)`
            by `created_at` DESCENDING; if `limit`, add `.limit(limit)`.
        saved=True (the Saved page): `.where(filter=firestore.FieldFilter(
            "user_state.saved", "==", True))` (a dotted path reaches into the nested
            user_state map), NO order_by; then sort the list in Python by
            `user_state.saved_at`, newest first, and cut it to `limit` if given.
        Turn each document into `StoredRecipe(id=d.id, **d.to_dict())`.

        Why sort in Python for saved: `where` on one field + `order_by` on another
        needs a COMPOSITE index in Firestore (you'd have to create it; the error
        message links to it). A pilot user has dozens of recipes, so sorting them
        in Python is free and needs no index. (saved=False isn't used; treat it like None.)
        """
        if saved:
            # Saved page: filter in Firestore, sort in Python (see "Why" above). The
            # limit has to come AFTER the sort: a Firestore .limit() here would keep
            # an arbitrary N recipes, not the N most recently saved.
            query = self._recipes(uid).where(
                filter=firestore.FieldFilter("user_state.saved", "==", True)
                )
            recipes = [StoredRecipe(id=d.id, **d.to_dict()) async for d in query.stream()]
            # `or r.created_at`: Python can't compare None with a datetime, so a
            # saved recipe that somehow has no saved_at would crash the sort.
            recipes.sort(key=lambda r: r.user_state.saved_at or r.created_at, reverse=True)
            return recipes[:limit]  # [:None] = the whole list

        # Everything (Home's recent recipes, the export): Firestore sorts AND limits,
        # so with ?limit=3 only 3 documents are read and sent.
        query = self._recipes(uid).order_by("created_at", direction=firestore.Query.DESCENDING)
        if limit:
            query = query.limit(limit)
        return [StoredRecipe(id=d.id, **d.to_dict()) async for d in query.stream()]

    async def count_saved(self, uid: str) -> int:
        """How many saved recipes, for the "Saved 12" badge in GET /me (Slice 4, step 1).

        A count aggregation: Firestore counts on the server and sends back one number
        instead of every document (1 read per 1000 docs counted).
            query = self._recipes(uid).where(filter=firestore.FieldFilter("user_state.saved", "==", True))
            result = await query.count().get()
            return result[0][0].value
        (`get()` returns a list of result lists, one result per aggregation asked for.)
        """
        query = self._recipes(uid).where(filter=firestore.FieldFilter("user_state.saved", "==", True))
        result = await query.count().get()
        return int(result[0][0].value)  # the library hands back a float (0.0); the API promises an int

    async def set_user_state(self, uid: str, recipe_id: str, state: RecipeUserState) -> None:
        """Overwrite only the recipe's `user_state` field (Slice 3, step 2).

        Use `.update({"user_state": state.model_dump()})` on the recipe document:
        `update` changes the named fields and leaves the rest (the recipe, generation
        metadata) alone; `set` would replace the whole document. `update` raises
        NotFound if the document is missing; callers check it exists first.
        """
        await self._recipes(uid).document(recipe_id).update({"user_state": state.model_dump()})


class EventRepo:
    """The event log and the features derived from it (HANDOFF §5, layers 2 and 3).

        users/{uid}/events/{event_id}  Event, append-only, one subcollection per user.
                                       All users at once (training export, BigQuery):
                                       db.collection_group("events"). So keep `uid`
                                       and `event_id` as fields, and never use the
                                       name `events` for any other collection.
        user_features/{uid}            UserFeatures, rebuilt from events by features.rebuild().

    Only add, never update or delete events: "Clear activity history" / "Delete
    profile" are the one exception (delete_all).
    """

    def __init__(self, client: firestore.AsyncClient):
        self.db = client

    # --- paths (references only, no network) ---
    def _events(self, uid: str):
        return self.db.collection("users").document(uid).collection("events")

    def _features(self):
        return self.db.collection("user_features")

    # --- events ---
    async def add_event(self, event: Event) -> None:
        """Append one event (Slice 3, step 2).

        `.document(event.event_id).set(event.model_dump())`. Unlike chats, keep
        `event_id` inside the fields too (don't exclude it): an exported events table
        needs it as a column.
        """
        await self._events(event.uid).document(event.event_id).set(event.model_dump())

    async def list_events(self, uid: str) -> list[Event]:
        """All of one user's events, oldest first (Slice 3, step 2).

        The path already narrows to one user, so Firestore can order by `ts` with
        its automatic single-field index (no composite index needed).
        """
        query = self._events(uid).order_by("ts")
        return [Event.model_validate(d.to_dict()) async for d in query.stream()]

    # --- runs: what the agent did and what it cost (Slice 5, feature 3) ---
    def _runs(self, uid: str):
        """Where one user's saved runs live (Slice 5, step 3c).

        In:  uid, the user.
        Out: the reference to the collection users/{uid}/runs.

        Same one-liner as `_events`, with "runs" at the end. A reference is only an
        address: nothing is read yet, so no await.
        """
        raise NotImplementedError("Slice 5, step 3c")

    async def add_run(self, trace: AgentTrace) -> None:
        """Save the full record of one agent run (Slice 5, step 3c).

        Goal: know later what each request did and cost. The log line is only a
        summary without user content; this is the whole record.
        Called by: Main.stream_agent, once per message, after the run has ended.

        In:  trace, the finished AgentTrace. It already carries its own uid and
             request_id, so nothing else is needed.
        Out: nothing. If Firestore fails, let the exception through: the caller
             catches it, so the user still gets their recipe.

        What to do: in `_runs(trace.uid)`, write a document whose id is
        `trace.request_id`, containing `trace.model_dump()`. Same pattern as
        add_event: keep request_id and uid inside the fields too.
        """
        raise NotImplementedError("Slice 5, step 3c")

    async def list_runs(self, uid: str) -> list[AgentTrace]:
        """All of one user's saved runs, oldest first (Slice 5, step 3c).

        Goal: runs hold the user's text, so they belong in "Request download".
        Called by: the GET /profile/export route.

        In:  uid, the user.
        Out: a list of AgentTrace, sorted by `created_at`. Empty list if there are none.

        What to do: same as list_events, but on `_runs(uid)`, ordered by
        "created_at", and turning each document into an AgentTrace.
        """
        raise NotImplementedError("Slice 5, step 3c")

    # --- derived features ---
    async def get_features(self, uid: str) -> UserFeatures | None:
        """user_features/{uid}, or None if it was never built (Slice 3, step 2).

        Same pattern as ProfileRepo.get_profile: `.get()`, then
        `UserFeatures.model_validate(snap.to_dict())` if it exists.
        """
        snap = await self._features().document(uid).get()
        return UserFeatures.model_validate(snap.to_dict()) if snap.exists else None

    async def put_features(self, features: UserFeatures) -> None:
        """Replace user_features/{features.uid} with this one (Slice 3, step 2).

        `.set(features.model_dump())`: a full replace on purpose, because the
        document is always recomputed whole from the events.
        """
        await self._features().document(features.uid).set(features.model_dump())

    async def delete_all(self, uid: str) -> None:
        """Delete every event of this user AND user_features/{uid} (Slice 4, step 4).

        The ONLY place events are ever deleted: the user's own "Clear history" and
        "Delete profile". Two awaits:
            await self.db.recursive_delete(self._events(uid))     # the whole subcollection
            await self._features().document(uid).delete()          # no error if it's missing
        The features doc must go too: it's derived from the events, so keeping it
        would keep the learned tastes the user asked to forget.

        To add (Slice 5, step 3c): one more recursive_delete, for `self._runs(uid)`.
        Runs hold the user's text, so "Clear history" must remove them as well.
        """
        await self.db.recursive_delete(self._events(uid))    # every doc in users/{uid}/events
        await self._features().document(uid).delete()        # deleting a missing doc is a no-op

class ProfileRepo:
    def __init__(self, client: firestore.AsyncClient):
        self.db = client

    def _user(self, uid: str):
        return self.db.collection("users").document(uid)

    def _memories(self, uid: str):
        return self._user(uid).collection("memories")

    # --- profile (users/{uid}) ---
    async def get_profile(self, uid: str) -> UserProfile | None:
        snap = await self._user(uid).get()
        return UserProfile.model_validate(snap.to_dict()) if snap.exists else None

    async def put_profile(self, uid: str, update: ProfileUpdate) -> UserProfile:
        """Write the profile from the onboarding form. A profile existing = onboarding done."""
        now = datetime.now(UTC)
        profile = UserProfile(**update.model_dump(), created_at=now, updated_at=now)
        await self._user(uid).set(profile.model_dump())
        return profile

    # --- memories (users/{uid}/memories/{id}) ---
    async def list_memories(self, uid: str) -> list[MemoryEntry]:
        query = self._memories(uid).order_by("created_at").limit(MAX_MEMORIES)
        return [MemoryEntry(id=d.id, **d.to_dict()) async for d in query.stream()]

    async def add_memory(self, uid: str, memoryentry: MemoryEntry) -> MemoryEntry:
        ...  # same pattern as ChatRepo.create_chat: uuid4().hex id, now, .set(model_dump(exclude={"id"}))
        await self._memories(uid).document(memoryentry.id).set(memoryentry.model_dump(exclude={"id"}))
        return memoryentry

    async def delete_memory(self, uid: str, memory_id: str) -> bool:
        """False if it didn't exist, so `forget` can tell the model."""
        ref = self._memories(uid).document(memory_id)
        if not (await ref.get()).exists:
            return False
        await ref.delete()
        return True

    # --- delete everything (users/{uid} and all subcollections) ---
    async def delete_user(self, uid: str) -> None:
        """Delete users/{uid} and everything under it (Slice 4, step 4).

        `await self.db.recursive_delete(self._user(uid))`

        Why not `self._user(uid).delete()`: in Firestore, deleting a document does
        NOT delete its subcollections. memories, chats (+ their messages), recipes
        and events would stay, orphaned under a path with no parent doc (the
        console shows that parent in italics). recursive_delete walks the tree and
        deletes every descendant, then the document itself.
        user_features/{uid} lives outside users/{uid}: EventRepo.delete_all removes it.
        """
        await self.db.recursive_delete(self._user(uid))


@firestore.async_transactional
async def _increment(tx, ref, uid: str, limit: int) -> int | None:
    """Add 1 to today's counter, unless the user is already at the limit (Slice 5, step 2b).

    Goal: the one place the daily limit is enforced. Reading and writing happen as a
    single unit, so two messages sent at once can't both use the last free slot.
    Called by: UsageRepo.use_one.

    In:  tx     the transaction, from `self.db.transaction()`
         ref    today's counter document, from `_today(uid)`
         uid    stored in the document as a field, so delete_all can find it
         limit  how many messages are allowed per day
    Out: the new count (1 for the first message today), or None if already at the
         limit, in which case nothing is written.

    May run more than once: if another request changed the doc meanwhile, Firestore
    calls it again from the top. So: reads first, then writes, and no side effects
    (no logging, no Gemini).
    """
    snap = await ref.get(transaction=tx)
    used = snap.get("count") if snap.exists else 0
    if used >= limit:
        return None
    tx.set(ref, {"uid": uid, "count": used + 1})
    return used + 1


def _next_reset() -> datetime:
    """When the daily counter next starts again from 0 (Slice 5, step 2b).

    Goal: lets the app say "more tomorrow" with a real time.
    Called by: UsageRepo.get and UsageRepo.use_one, to fill `UsageInfo.resets_at`.

    In:  nothing; it looks at the current time.
    Out: the next midnight in UTC, as a datetime WITH a timezone (subtracting a
         datetime without one from `datetime.now(UTC)` raises a TypeError).

    What to do: take today's UTC date, add one day, and combine it with 00:00 and
    UTC: `datetime.combine(<date>, time.min, UTC)`. Import `time` and `timedelta`
    from datetime.
    """

    raise NotImplementedError("Slice 5, step 2b")


class UsageRepo:
    """Counts each user's messages per day (Slice 5, feature 1: the daily limit).

    One small document per user per day: usage/{uid}_{yyyymmdd} = {uid, count}.
    Nothing is ever reset: tomorrow's date gives a different document id, and a
    document that doesn't exist yet means 0 used.
    """

    def __init__(self, client: firestore.AsyncClient):
        self.db = client

    def _today(self, uid: str):
        """Where this user's counter for today lives (Slice 5, step 2b).

        Goal: the date in the id is what makes the limit daily.
        Called by: `get` and `use_one`, so both always look at the same document.

        In:  uid, the user.
        Out: the reference to the document usage/{uid}_{yyyymmdd}, for example
             usage/abc123_20261220. Only an address: nothing is read, so no await.

        What to do: format the current UTC time (`datetime.now(UTC)`) as yyyymmdd
        with strftime("%Y%m%d"), and build the document reference from that.
        """
        
        raise NotImplementedError("Slice 5, step 2b")

    async def get(self, uid: str) -> UsageInfo:
        """How much of today's allowance is used, without using any (Slice 5, step 2b).

        Goal: the "Recipes left today 27 / 30" number when the app loads.
        Called by: the GET /me route, and use_generation when it needs the reset time.

        In:  uid, the user.
        Out: UsageInfo with
               used       the document's `count`, or 0 if there is no document yet
               limit      DAILY_LIMIT (from backend.app.config)
               resets_at  _next_reset()

        What to do: read `_today(uid)` once and build the UsageInfo. Never write
        here: loading the page must not cost the user a message.
        """
        raise NotImplementedError("Slice 5, step 2b")

    async def use_one(self, uid: str) -> UsageInfo | None:
        """Use up one message from today's allowance, if there is one left (Slice 5, step 2b).

        Goal: called before Gemini, so a user over the limit costs nothing.
        Called by: use_generation in deps.py, once per message sent.

        In:  uid, the user.
        Out: UsageInfo with the count AFTER adding this message (used=1 for the
             first one today), or None if the user was already at the limit.

        What to do: call `_increment` with a new transaction (`self.db.transaction()`),
        today's document, the uid and DAILY_LIMIT. Pass a None straight on;
        otherwise put the new count in a UsageInfo, as in `get`.
        It doesn't raise the 429 itself: repos know about Firestore, not about HTTP.
        """
        raise NotImplementedError("Slice 5, step 2b")

    async def delete_all(self, uid: str) -> None:
        """Delete every daily counter this user has (Slice 5, step 2b).

        Goal: "Delete profile" leaves nothing behind. The counters live outside
        users/{uid}, so ProfileRepo.delete_user doesn't reach them.
        Called by: the DELETE /profile route only. NOT "Clear history": that would
        let a user reset their own limit.

        In:  uid, the user.
        Out: nothing. A user with no counters is fine, not an error.

        What to do: query the `usage` collection where the field `uid` equals this
        uid, and delete each document found (`await d.reference.delete()`, as in
        ChatRepo.clear_chat).
        """
        raise NotImplementedError("Slice 5, step 2b")
