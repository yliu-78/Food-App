"""Recipes.

Two layers:
- `Recipe` is what the writer agent produces (its ADK `output_schema`). It contains
  only things the LLM decides.
- `StoredRecipe` wraps it with things the *system* knows: IDs, the allergen-check
  result, generation metadata and the user's state (saved, cooked, rating).
  Stored at Firestore `users/{uid}/recipes/{recipeId}`.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from backend.app.models.common import SourceLink
from backend.app.models.event import EventType
from backend.app.vocab.ids import AllergenId, CuisineId, DietId, IngredientId, SpiceLevel


class Ingredient(BaseModel):
    name: str  # as displayed: "boneless chicken thighs"
    ingredient_id: IngredientId | None = None  # mapped to the vocabulary; used by the allergen checker
    quantity: float | None = None  # null for "to taste"
    unit: str | None = Field(default=None, description='Metric, UK English: "g", "ml", '
                             '"tsp", "tbsp", "clove", "to taste". Never cups or ounces.')
    notes: str | None = None  # "1 grated, 2 sliced"


class Step(BaseModel):
    """Flexible slot: one method step."""
    text: str = Field(description="One step. Markdown allowed (bold for key moments). "
                      "Include sensory cues: 'until golden and smells nutty'.")
    tip: str | None = Field(default=None, description="Optional aside for this step only: "
                            "a technique explanation, a common mistake, a shortcut.")
    timer_minutes: int | None = Field(default=None, ge=0, description="Set only for a "
                                      "hands-off wait (simmer, bake, rest).")


class RecipeNote(BaseModel):
    """Flexible slot, the catch-all: a titled markdown section the LLM decides to add."""
    title: str = Field(description='Short heading of your choice: "Why this works", '
                       '"Make ahead", "No oven?".')
    body: str = Field(description="Markdown. Don't repeat the steps.")


class Recipe(BaseModel):
    """The recipe the agent returns: a structured core plus flexible slots (HANDOFF §6).

    - Core: the fields code relies on (allergen check, filters, scaling, recommender
      features). Typed, mapped to the vocabularies.
    - Slots: `steps` (text + tip), `notes`, `substitutions`: free text, markdown
      allowed. Only people read them, so the LLM's tone and the user's formatting
      wishes go here. The LLM never adds new fields; `notes` is the catch-all.

    Every `Field(description=...)` here is sent to Gemini as part of the output
    schema, so descriptions are prompt text attached to the exact field."""

    schema_version: int = 1
    title: str
    summary: str
    cuisine_id: CuisineId
    servings: int = Field(ge=1)
    prep_minutes: int = Field(ge=0)
    cook_minutes: int = Field(ge=0)  # the card's "Total" = prep + cook, computed on the frontend
    difficulty: Literal["easy", "medium", "hard"]
    spice_level: SpiceLevel
    ingredients: list[Ingredient]
    main_ingredient_ids: list[IngredientId] = []  # snapshotted into events as features
    steps: list[Step]
    equipment: list[str] = Field(default=[], description='UK English: "hob", "frying '
                                 'pan", "baking tray", "cling film". Only what the user has.')
    dietary_tags: list[DietId] = []
    allergens_present: list[AllergenId] = []  # the model's declaration; double-checked by code. Drives "Contains: milk"
    substitutions: list[str] = []  # "Swap: chicken thighs for firm tofu..."
    # Filled by Main from grounding metadata. The LLM made up URLs when left to it.
    sources: list[SourceLink] = Field(default=[], description="Always leave empty: the "
                                      "system fills it from your searches.")
    suggested_tweaks: list[str] = Field(
        default=[],
        max_length=4,
        description='2 to 4 short follow-ups shown as tappable chips under the card, '
                    '2 to 5 words each: "Make it vegetarian", "Less garlic". Not sentences.',
    )
    notes: list[RecipeNote] = Field(default=[], description="0 to 3 extra sections, only "
        "if they add something: the why, make-ahead/storage, an equipment alternative, "
        "the user's formatting wishes. Never a place for new ingredients.")

    @field_validator("steps", mode="before")
    @classmethod
    def _upgrade_plain_steps(cls, v):
        """Read-time upgrade: recipes stored before 2026-12-12 have `steps` as plain
        strings. Turns "Mix the marinade." into {"text": "Mix the marinade."} so old
        Firestore docs (and a model that slips back to strings) still load."""
        if isinstance(v, list):
            return [{"text": s} if isinstance(s, str) else s for s in v]
        return v


class AllergenCheck(BaseModel):
    """Result of the deterministic check in safety/allergens.py. A recipe that fails
    is never shown, so `passed` is always true on recipes the client sees; the field
    exists for stored debugging and eval data."""

    passed: bool
    checked_allergens: list[AllergenId]  # drives the "Checked: no peanuts" badge
    checked_other: list[str] = []  # free-text allergens that were string-matched
    attempts: int = 1  # 2 if the first generation failed and was regenerated


class GenerationMetadata(BaseModel):
    """How the recipe was produced: for debugging, evals, cost tracking and future
    training data. Mostly hidden from users; latency_ms drives the "14.2 s" label."""

    prompt: str
    model: str
    pipeline_version: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    research_notes: str | None = None
    search_queries: list[str] = []
    search_entry_point_html: str | None = Field(
        default=None,
        description="Google Search suggestions widget, if grounding display rules require showing it.",
    )


class RecipeUserState(BaseModel):
    """The current state of the buttons on a recipe card. The event log keeps the full
    history; this is just "what is true now", so the card renders correctly."""

    saved: bool = False
    saved_at: datetime | None = None
    cooked: bool = False
    rating: Literal["up", "down"] | None = None

    def apply(self, event_type: EventType, ts: datetime) -> "RecipeUserState":
        """Work out the card's new button state after one button tap (Slice 3, step 1).

        IN ONE SENTENCE
            `self` is how the four buttons look now; `event_type` is what the user just
            did; return how the four buttons should look afterwards.

        INPUTS
            self        the current state, e.g. RecipeUserState(saved=False, cooked=False,
                        rating="up")  (👍 is lit, nothing else)
            event_type  what happened: "save", "unsave", "cooked", "thumbs_up",
                        "thumbs_down", or something that isn't a button ("impression",
                        "view", "swap", "regenerate", "dismiss")
            ts          when it happened (a datetime). Only used for saved_at.

        OUTPUT
            A RecipeUserState: the state after the tap. Nothing else: no Firestore, no
            HTTP, no printing. The caller decides what to do with it.

        WHAT TO DO, per event_type (self = before, return value = after)
            "save"         already saved?  → return self unchanged (keeps the first saved_at)
                           else            → saved=True, saved_at=ts
            "unsave"       → saved=False, saved_at=None
            "cooked"       → cooked = not self.cooked        (tap again = undo)
            "thumbs_up"    rating was "up"?   → rating=None  (tap again = undo)
                           else               → rating="up"  (also replaces "down")
            "thumbs_down"  rating was "down"? → rating=None
                           else               → rating="down"
            anything else  → return self unchanged
            Fields not mentioned stay as they were.

        HOW TO RETURN A CHANGED STATE
            Don't assign to self (no `self.saved = True`). Make a copy with the changes:
                return self.model_copy(update={"saved": False, "saved_at": None})
            Why: record_action compares the result with the old state
            (`new != recipe.user_state`) to decide whether to write to Firestore. If you
            changed self, old and new would be the same object and always look equal.

        EXAMPLES (= the tests in tests/unit/test_user_state.py)
            RecipeUserState().apply("save", T0)                → saved=True, saved_at=T0
            ...that.apply("save", T1)                          → unchanged, saved_at still T0
            RecipeUserState(rating="up").apply("thumbs_up", T) → rating=None
            RecipeUserState(rating="up").apply("thumbs_down", T) → rating="down"
            RecipeUserState(cooked=True).apply("cooked", T)    → cooked=False
            any state .apply("view", T)                        → equal to the input

        WHERE IT'S CALLED (you write those callers later)
            1. events.record_action (step 5), once per tap:
                 POST /feedback → post_feedback → record_action →
                 new = recipe.user_state.apply("thumbs_up", now) → saved to Firestore →
                 returned to the browser as JSON → the card redraws its buttons.
            2. features.compute_features (step 4), to recount from the event log:
                 state = RecipeUserState()
                 for e in that recipe's events, oldest first:
                     state = state.apply(e.type, e.ts)
               which gives "what's true now" for scoring. That's why ts is passed in,
               not datetime.now(): a replayed old save keeps its real time.
        """
        if event_type == "save":
            if self.saved:
                return self  # keep the first saved_at
            return self.model_copy(update={"saved": True, "saved_at": ts})
        if event_type == "unsave":
            return self.model_copy(update={"saved": False, "saved_at": None})
        if event_type == "cooked":
            return self.model_copy(update={"cooked": not self.cooked})  # tap again = undo
        if event_type == "thumbs_up":
            return self.model_copy(update={"rating": None if self.rating == "up" else "up"})
        if event_type == "thumbs_down":
            return self.model_copy(update={"rating": None if self.rating == "down" else "down"})
        return self  # impression, view, swap, regenerate, dismiss: no button changes


class StoredRecipe(BaseModel):
    """GET /recipes/{id}, and the recipe inside a chat message."""

    id: str
    chat_id: str | None  # null if the chat was cleared but the recipe was saved
    recipe: Recipe
    allergen_check: AllergenCheck
    user_state: RecipeUserState = RecipeUserState()
    generation: GenerationMetadata | None = None  # omitted from list/chat responses to keep them small
    # The recipe this one was tweaked from (HANDOFF §6 "Chat sessions"). Set by Main
    # once the recipe-tweaks skill exists; None for a fresh recipe.
    parent_recipe_id: str | None = None
    created_at: datetime


class RecipeSummary(BaseModel):
    """One card on the Saved page or in Home's "Recent recipes". Contains everything
    the client-side filters need (Cooked, Under 30 min, Vegetarian, Liked) and the
    search box (title + summary)."""

    id: str
    title: str
    summary: str
    cuisine_id: CuisineId
    total_minutes: int
    servings: int
    dietary_tags: list[DietId] = []
    saved: bool
    saved_at: datetime | None = None
    cooked: bool = False
    rating: Literal["up", "down"] | None = None
    created_at: datetime

    @classmethod
    def from_stored(cls, s: StoredRecipe) -> "RecipeSummary":
        """The card for one stored recipe (Slice 4, step 1).

        `return cls(...)` with each field copied from its place in StoredRecipe:
            id, created_at                      → s.id, s.created_at
            title, summary, cuisine_id,
            servings, dietary_tags              → s.recipe.<same name>
            total_minutes                       → s.recipe.prep_minutes + s.recipe.cook_minutes
            saved, saved_at, cooked, rating     → s.user_state.<same name>
        Pure, so it's tested without Firestore (tests/unit/test_recipe_summary.py).
        """
        r, state = s.recipe, s.user_state
        return cls(
            id=s.id, created_at=s.created_at,
            title=r.title, summary=r.summary, cuisine_id=r.cuisine_id,
            servings=r.servings, dietary_tags=r.dietary_tags,
            total_minutes=r.prep_minutes + r.cook_minutes,
            saved=state.saved, saved_at=state.saved_at, cooked=state.cooked, rating=state.rating,
        )
