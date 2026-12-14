"""GET /vocab: the ID → label lists behind every chip on the onboarding and
profile screens, served from app/vocab so the frontend never keeps its own copy.

See chats.py for the annotated walkthrough of how a router file is put together.
"""

from fastapi import APIRouter

from backend.app.auth import CurrentUser
from backend.app.errors import errors
from backend.app.models import Vocab, VocabEntry
from backend.app.vocab.lists import (
    ALLERGEN_LABELS,
    CUISINE_LABELS,
    DIET_LABELS,
    EQUIPMENT_LABELS,
    INGREDIENT_LABELS,
)

router = APIRouter(tags=["vocab"])


def _entries(labels: dict[str, str]) -> list[VocabEntry]:
    return [VocabEntry(id=k, label=v) for k, v in labels.items()]


@router.get("/vocab", responses=errors(401))
def get_vocab(uid: CurrentUser) -> Vocab:
    """The option lists behind every chip: allergens, diets, cuisines, kit, ingredients.

    User: the chips on the onboarding form and the Profile page ("Tree nuts",
    "Air fryer"), and the "Turkish-inspired" label on a recipe card.
    Frontend: loads it once when those screens open; shows each `label` and sends
    back the `id` (e.g. "tree_nuts") in PUT /profile.
    Backend: fixed lists from app/vocab/lists.py, no database. The ids are the ones
    PUT /profile accepts, so the form can only offer valid choices.
    """
    # Plain `def`: no Firestore or other I/O, just fixed lists from code.
    return Vocab(
        allergens=_entries(ALLERGEN_LABELS),
        diets=_entries(DIET_LABELS),
        cuisines=_entries(CUISINE_LABELS),
        equipment=_entries(EQUIPMENT_LABELS),
        ingredients=_entries(INGREDIENT_LABELS),
    )
