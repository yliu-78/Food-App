"""The two interfaces of the recommendation pipeline. Complete: nothing to fill in.

What a Protocol is: Python's "duck typing, but checked". Any class with a matching
`name` attribute and `rank` method IS a Ranker, without inheriting from it (like
LangChain's Runnable idea, minus the base class). The type checker verifies it;
at runtime it's just a normal class. So a future `ModelRanker` (a trained model)
only has to have the same method to drop in.
"""

from typing import Any, Protocol

from backend.app.models import StoredRecipe, UserFeatures


class CandidateSource(Protocol):
    """Produces candidate items for a request.

    MVP: the LLM pipeline in Main.handle_message is the only source and isn't
    wrapped in this yet. Later: saved recipes the user liked, a recipe catalogue,
    restaurants (HANDOFF §7).
    """

    name: str  # goes into Event.source, e.g. "llm_v1"

    async def retrieve(self, uid: str, context: dict[str, Any]) -> list[StoredRecipe]: ...


class Ranker(Protocol):
    """Orders candidates for one user, best first. Must not drop or add items:
    filtering is hard_filter's job, so a ranker can never hide a safety problem."""

    name: str  # e.g. "passthrough_v1", "heuristic_v1"; logged with impressions later

    def rank(
        self, candidates: list[StoredRecipe], features: UserFeatures | None
    ) -> list[StoredRecipe]: ...
