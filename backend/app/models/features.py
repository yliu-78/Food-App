"""Derived features (layer 3 in HANDOFF §5): what we inferred from the event log.

Stored at user_features/{uid}. Never edited by hand and never the source of truth:
`features.rebuild(uid, ...)` recomputes the whole document from the user's events,
so the scoring logic can change and every user can be recomputed. Later, a trained
model's outputs (embeddings, learned weights) go in this same slot.

Stored-only: no endpoint returns it. The agent sees a short text summary of it via
build_profile_context() (features.features_summary).
"""

from datetime import datetime

from pydantic import BaseModel

from backend.app.vocab.ids import CuisineId, IngredientId


class UserFeatures(BaseModel):
    uid: str
    version: str  # which logic produced it ("heuristic_v1"); bump when the scoring changes
    rebuilt_at: datetime
    event_count: int = 0  # how many events were read
    item_count: int = 0  # how many distinct recipes those events were about
    # Scores in [-1, 1], like the SoftPreferences weights: + liked, - disliked.
    # Only ids that appeared in some event are present.
    cuisine_scores: dict[CuisineId, float] = {}
    ingredient_scores: dict[IngredientId, float] = {}
    rejected_ingredients: list[IngredientId] = []  # score below features.REJECT_BELOW, sorted A→Z
