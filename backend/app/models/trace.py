"""Agent run traces: everything the agent did during one request.

Stored-only (never sent over the API, never fed back to the agent; chat history
does that). Planned home: Firestore `users/{uid}/runs/{request_id}`, under the
user so "Delete profile" removes it. It holds the user's text and the model's
output, which is why only the summary fields go to Cloud Logging.

No ADK imports here: main.py builds this from an ADK Session. Events are stored as
JSON strings (ADK's Event.model_dump_json) because Firestore rejects arrays nested
directly in arrays, and strings load straight back with Event.model_validate_json.
"""

import re
from datetime import datetime

from pydantic import BaseModel


class AgentTrace(BaseModel):
    request_id: str
    uid: str
    created_at: datetime
    model: str
    adk_version: str  # Event's shape changes between ADK versions
    latency_ms: int
    error: str | None = None  # "ErrorType: text" when the run raised, or "disconnected"
    chat_id: str | None = None
    cost_usd: float | None = None

    # Summary: cheap to query. All safe to log except search_queries (see summary()).
    skills_loaded: list[str] = []  # load_skill calls; also what the routing evals check
    tool_calls: list[str] = []  # every function call, in order (Search isn't one: see search_queries)
    search_queries: list[str] = []  # from grounding_metadata: Search runs inside Gemini
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0  # usually most of the cost

    # Full detail.
    final_state: dict = {}  # session.state at the end: user_profile, reply, activated skills
    events: list[str] = []  # one ADK Event JSON string per event, oldest first

    # Guardrails
    blocked: bool = False

    def summary(self) -> dict:
        """The fields that are safe to send to Cloud Logging. `search_queries` says
        something about the user and `error` can quote the model's output, so the log
        gets a count and the error's type instead."""
        fields = self.model_dump(
            mode="json", exclude={"final_state", "events", "search_queries", "error"})
        fields["searches"] = self.tool_calls.count("google_search_agent")
        fields["error_type"] = re.match(r"\w*", self.error).group() if self.error else None
        return fields
