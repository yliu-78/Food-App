"""Display labels for every vocabulary id, served by GET /vocab.

The ids are the source of truth (vocab/ids.py); these dicts only add a human label.
Keys of the Literal-backed dicts must match the Literal values exactly
(tests/unit/vocab/test_lists.py checks this).
"""
from backend.app.vocab.ids import AllergenId, CuisineId, DietId, EquipmentId, IngredientId

ALLERGEN_LABELS: dict[AllergenId, str] = {
    "celery": "Celery",
    "gluten": "Gluten",
    "crustaceans": "Crustaceans",
    "eggs": "Eggs",
    "fish": "Fish",
    "lupin": "Lupin",
    "milk": "Milk",
    "molluscs": "Molluscs",
    "mustard": "Mustard",
    "tree_nuts": "Tree nuts",
    "peanuts": "Peanuts",
    "sesame": "Sesame",
    "soya": "Soya",
    "sulphites": "Sulphites",
}

DIET_LABELS: dict[DietId, str] = {
    "vegetarian": "Vegetarian",
    "vegan": "Vegan",
    "pescatarian": "Pescatarian",
    "halal": "Halal",
    "kosher": "Kosher",
    "gluten_free": "Gluten-free",
    "dairy_free": "Dairy-free",
}

EQUIPMENT_LABELS: dict[EquipmentId, str] = {
    "oven": "Oven",
    "grill": "Grill",
    "hob": "Hob",
    "microwave": "Microwave",
    "air_fryer": "Air fryer",
    "slow_cooker": "Slow cooker",
    "blender": "Blender",
    "food_processor": "Food processor",
}

# CuisineId is a plain str, so this dict IS the list of valid cuisines.
CUISINE_LABELS: dict[CuisineId, str] = {
    "british": "British",
    "irish": "Irish",
    "french": "French",
    "italian": "Italian",
    "spanish": "Spanish",
    "portuguese": "Portuguese",
    "greek": "Greek",
    "turkish": "Turkish",
    "german": "German",
    "polish": "Polish",
    "scandinavian": "Scandinavian",
    "eastern_european": "Eastern European",
    "middle_eastern": "Middle Eastern",
    "lebanese": "Lebanese",
    "persian": "Persian",
    "moroccan": "Moroccan",
    "north_african": "North African",
    "west_african": "West African",
    "east_african": "East African",
    "indian": "Indian",
    "pakistani": "Pakistani",
    "sri_lankan": "Sri Lankan",
    "nepalese": "Nepalese",
    "chinese": "Chinese",
    "japanese": "Japanese",
    "korean": "Korean",
    "thai": "Thai",
    "vietnamese": "Vietnamese",
    "malaysian": "Malaysian",
    "indonesian": "Indonesian",
    "filipino": "Filipino",
    "american": "American",
    "cajun_creole": "Cajun & Creole",
    "mexican": "Mexican",
    "caribbean": "Caribbean",
    "brazilian": "Brazilian",
    "peruvian": "Peruvian",
    "argentinian": "Argentinian",
    "mediterranean": "Mediterranean",
    "fusion": "Fusion",
    "other": "Other",
}

# Filled with the full ingredient list + synonyms (progress.md Next step 9).
INGREDIENT_LABELS: dict[IngredientId, str] = {}
