"""Label dicts must cover exactly the Literal ids: a missing key = a missing chip,
an extra key = a chip whose id PUT /profile rejects with 422."""
from typing import get_args

import pytest

from backend.app.vocab.ids import AllergenId, DietId, EquipmentId
from backend.app.vocab.lists import ALLERGEN_LABELS, CUISINE_LABELS, DIET_LABELS, EQUIPMENT_LABELS


@pytest.mark.parametrize("labels, literal", [
    (ALLERGEN_LABELS, AllergenId),
    (DIET_LABELS, DietId),
    (EQUIPMENT_LABELS, EquipmentId),
])
def test_labels_match_literal(labels, literal):
    assert set(labels) == set(get_args(literal))


def test_cuisine_ids_are_snake_case():
    assert all(k == k.lower() and " " not in k for k in CUISINE_LABELS)
