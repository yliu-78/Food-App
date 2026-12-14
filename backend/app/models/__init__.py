"""Pydantic models: the single source of truth for every data shape.

FastAPI turns these into the OpenAPI schema, which generates the frontend's
TypeScript types. Change a shape here, never in the frontend.
"""

from backend.app.models.chat import (
    Chat,
    ChatDetail,
    ChatMessage,
    DoneEvent,
    ErrorEvent,
    MessageContent,
    MessageEvent,
    RecipeContent,
    SendMessageRequest,
    StatusEvent,
    StreamEvent,
    TextContent,
    ThinkingEvent,
)
from backend.app.models.common import ErrorResponse, ItemType, Page, SourceLink
from backend.app.models.event import Event, FeedbackRequest
from backend.app.models.export import DataExport
from backend.app.models.features import UserFeatures
from backend.app.models.profile import (
    HardConstraints,
    MeResponse,
    Practical,
    ProfileUpdate,
    SoftPreferences,
    UsageInfo,
    UserProfile,
    Vocab,
    VocabEntry,
)
from backend.app.models.recipe import (
    AllergenCheck,
    GenerationMetadata,
    Ingredient,
    Recipe,
    RecipeNote,
    RecipeSummary,
    RecipeUserState,
    Step,
    StoredRecipe,
)

__all__ = [
    "AllergenCheck",
    "Chat",
    "ChatDetail",
    "ChatMessage",
    "DataExport",
    "DoneEvent",
    "ErrorEvent",
    "ErrorResponse",
    "Event",
    "FeedbackRequest",
    "GenerationMetadata",
    "HardConstraints",
    "Ingredient",
    "ItemType",
    "MeResponse",
    "MessageContent",
    "MessageEvent",
    "Page",
    "Practical",
    "ProfileUpdate",
    "Recipe",
    "RecipeContent",
    "RecipeNote",
    "RecipeSummary",
    "RecipeUserState",
    "SendMessageRequest",
    "SoftPreferences",
    "SourceLink",
    "StatusEvent",
    "Step",
    "StoredRecipe",
    "StreamEvent",
    "TextContent",
    "ThinkingEvent",
    "UsageInfo",
    "UserFeatures",
    "UserProfile",
    "Vocab",
    "VocabEntry",
]
