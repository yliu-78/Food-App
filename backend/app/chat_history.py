"""The conversation so far, as text for the agent (Slice 4, step 6).

ADK sessions last one request (HANDOFF §6), so the agent remembers nothing between
messages. To let it tweak "the recipe above", Main loads the chat's earlier messages
from Firestore and passes them in as text, the same way the profile is passed:
session state → `instruction()` in agents/food_agent/agent.py.

Both functions are pure (messages in, str out), so they're tested without Firestore:
    uv run pytest tests/unit/test_chat_history.py -v
"""

from backend.app.models import ChatMessage
from backend.app.recipe_markdown import recipe_to_markdown

# How many earlier messages the agent sees. A tweak usually refers to the last
# recipe, 1-2 messages back; 6 leaves room for "no, the one before".
MAX_HISTORY_MESSAGES = 6


def latest_recipe_id(messages: list[ChatMessage]) -> str | None:
    """The id of the most recent recipe in the chat, or None if it has none (Slice 4, step 6).

    Walk `messages` from the END (`reversed(messages)`); return the first
    `m.content.recipe.id` where `m.content.kind == "recipe"`. None if no recipe.

    Main uses it as `parent_recipe_id` when the agent ran the recipe-tweaks skill:
    "make it spicier" always means the latest recipe. Code decides this, not the
    LLM, so the LLM can't link a tweak to the wrong (or a made-up) recipe.
    """
    for m in reversed(messages):
        if m.content.kind == "recipe":
            return m.content.recipe.id
    return None


def render_history(messages: list[ChatMessage], max_messages: int = MAX_HISTORY_MESSAGES) -> str:
    """The last `max_messages` messages as plain text, oldest first (Slice 4, step 6).

    Return "" for an empty list (a new chat: instruction() then adds nothing).
    Otherwise one block per message, blocks joined with a blank line ("\\n\\n"):
        user, text        → "USER: {text}"
        assistant, text   → "ASSISTANT: {text}"
        assistant, recipe → only the LATEST recipe in the chat (see latest_recipe_id)
                            in full; older recipes as one line, to save tokens:
            latest: "ASSISTANT: {message}\\n" + recipe_to_markdown(content.recipe.recipe)
            older:  "ASSISTANT: {message}\\n[earlier recipe: {title}]"
    (`recipe_to_markdown` is in backend.app.recipe_markdown.) Note that the
    latest recipe is looked up over ALL `messages`, before slicing to the last
    `max_messages`.
    """
    latest_id = latest_recipe_id(messages)  # over ALL messages, before slicing
    blocks = []
    for m in messages[-max_messages:]:      # the LAST n, still oldest first
        label = m.role.upper()
        c = m.content
        if c.kind == "text":
            blocks.append(f"{label}: {c.text}")
        elif c.recipe.id == latest_id:
            blocks.append(f"{label}: {c.message}\n" + recipe_to_markdown(c.recipe.recipe))
        else:
            blocks.append(f"{label}: {c.message}\n[earlier recipe: {c.recipe.recipe.title}]")
    return "\n\n".join(blocks)              # [] -> ""


