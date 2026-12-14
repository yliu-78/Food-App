"""MVP implementations of the recommend/ pipeline (Slice 3, step 6).

Plain, deterministic Python. Each class satisfies the Ranker protocol in
protocols.py just by having `name` and `rank`.

Tests: tests/unit/recommend/test_heuristics.py
"""

from backend.app.models import StoredRecipe, UserFeatures, UserProfile


def hard_filter(candidates: list[StoredRecipe], profile: UserProfile | None) -> list[StoredRecipe]:
    """Drop candidates that break the user's hard constraints. Order is kept.

    A candidate is dropped if:
    - any of its `recipe.allergens_present` is in `profile.hard.allergens`, or
    - any of `profile.hard.dietary_rules` is missing from its `recipe.dietary_tags`
      (a vegetarian user needs "vegetarian" in the tags).
    No profile → return the list unchanged.

    This is a cheap pre-filter on what the recipe DECLARES. It is not the safety
    check: safety/allergens.py (Step D) re-checks every ingredient in code.
    """
    raise NotImplementedError("Slice 3, step 6")


class PassThroughRanker:
    """Keeps the order the source produced. The MVP default."""

    name = "passthrough_v1"

    def rank(self, candidates: list[StoredRecipe], features: UserFeatures | None) -> list[StoredRecipe]:
        """Return a NEW list with the same items in the same order (`list(candidates)`),
        so a caller sorting the result can't change the caller's list."""
        raise NotImplementedError("Slice 3, step 6")


class HeuristicRanker:
    """Best first by the user's learned scores (features.py)."""

    name = "heuristic_v1"

    def score(self, candidate: StoredRecipe, features: UserFeatures) -> float:
        """One candidate's score:

            features.cuisine_scores.get(<its cuisine_id>, 0.0)
          + the mean of features.ingredient_scores.get(i, 0.0) over its
            recipe.main_ingredient_ids (0.0 if it has none)
          - 1.0 if any of its main ingredients is in features.rejected_ingredients
        """
        raise NotImplementedError("Slice 3, step 6")

    def rank(self, candidates: list[StoredRecipe], features: UserFeatures | None) -> list[StoredRecipe]:
        """Highest score first. No features (new user) → keep the original order.

        `sorted(candidates, key=lambda c: self.score(c, features), reverse=True)`.
        Python's sort is stable, so equal scores keep the source's order.
        """
        raise NotImplementedError("Slice 3, step 6")
