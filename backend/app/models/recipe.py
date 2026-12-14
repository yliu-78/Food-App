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
        """The state after one more event: the "reducer" of the event log (Slice 3, step 1).

        Like a LangGraph reducer: (old state, update) -> new state. Two callers use it
        and must get the same answer:
        - events.record_action(): a button was tapped → new user_state for the card.
        - features.compute_features(): replays ALL of a recipe's events, oldest first,
          starting from RecipeUserState(), to rebuild "what is true now" from the log.

        Rules:
        - "save":   saved=True, saved_at=ts. Already saved → return it unchanged (keep
                    the first saved_at), so a retried PUT changes nothing.
        - "unsave": saved=False, saved_at=None.
        - "cooked": flip `cooked` (tapping "I cooked it" again undoes it).
        - "thumbs_up":   rating="up", or None if it already was "up" (toggle off).
        - "thumbs_down": rating="down", or None if it already was "down". Going from
                         "up" to "down" in one tap is fine: the new rating replaces it.
        - anything else (impression, view, swap, regenerate, dismiss): unchanged.

        Never change `self`: return a new object with `self.model_copy(update={...})`.
        Pure: no Firestore, no clock (`ts` is passed in), so tests can call it directly.

        Tests: tests/unit/test_user_state.py
        """
        raise NotImplementedError("Slice 3, step 1")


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
