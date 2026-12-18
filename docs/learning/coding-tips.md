# Coding tips

Lessons from bugs in this repo, each with the example that taught it. Add to it as new ones come up.

## 1. Know every shape your data can take

Before writing code that reads some data, open its model definition and check what shapes the value can have. A `Union`, or a `kind` field, means "this value can have several shapes", so the code needs one branch per shape.

**Example (Slice 4, step 6, `render_history`).** A chat message's `content` is one of two models ([models/chat.py](../../backend/app/models/chat.py)):

```python
class TextContent(BaseModel):      # a chat bubble
    kind: Literal["text"] = "text"
    text: str

class RecipeContent(BaseModel):    # a recipe card
    kind: Literal["recipe"] = "recipe"
    recipe: StoredRecipe           # title, steps... are in recipe.recipe
    message: str = ""              # the words above the card
```

The first version read `content["text"]` for every message. Recipe messages have no `text`, so they came out as `ASSISTANT: {}`, and the recipe never reached the agent. This wasn't a rare edge case: every chat with a recipe has both kinds. The fix branches on `kind`:

```python
c = m.content
if c.kind == "text":
    block = f"{label}: {c.text}"
else:                              # "recipe"
    block = f"{label}: {c.message}\n" + recipe_to_markdown(c.recipe.recipe)
```

**Check:** with VS Code's type checking set to `basic` (Settings → "Python › Analysis: Type Checking Mode"), Pylance underlines `m.content.text` and warns that `text` isn't an attribute of `RecipeContent`, before you've run anything.

## 2. If a value might be missing: is that valid, or a bug?

For each value that might be absent, decide which case you're in:

| Missing is… | Example | Do |
|---|---|---|
| **valid**: optional by design | `chat_history` in session state (a new chat has none); an optional config value; a field older Firestore documents lack | `.get(key, default)` with a default that **means something** (`""` = nothing to add, not `{}`) |
| **a bug**: the field is required, so it being absent means your assumption about the data is wrong | `text` on a message: Pydantic guarantees it on `TextContent`, so if it's missing you're holding a `RecipeContent` | Read it directly (`m.content.text`, `d["key"]`) and let it **fail fast** |

**Why fail fast.** A default doesn't handle the bug, it hides it:
- `.get("text", {})` → no error; `"ASSISTANT: {}"` goes quietly into the prompt; you'd only notice from odd agent replies (40 s per try) with no clue where to look.
- `m.content.text` → `AttributeError: 'RecipeContent' object has no attribute 'text'` on the exact line. In the API, `handle_message`'s `try` logs the stack trace and sends the user an `ErrorEvent`: visible, not a silently worse answer.

"Handling" a case means doing something meaningful for it (for a recipe: read `message` and the recipe). A default that lets the code carry on with garbage doesn't count.

**Rule of thumb for this codebase:** validate once at the edge, then trust the types inside. Pydantic validates when data comes in (request bodies, Firestore reads). After that, required fields are guaranteed: read them directly. Save `.get` with defaults for what's genuinely optional.
