---
name: recipe-tweaks
description: >
  Change a recipe that is already in this chat, returned as a complete new version
  of that recipe. Use when the user asks to alter the latest recipe: "make it
  spicier", "swap the chicken for tofu", "halve it", "no oven please", or taps one
  of the suggested tweak chips.
  Do NOT use for a brand-new dish or "something completely different": use
  recipe-creation. Do NOT use if there is no recipe earlier in the chat: use
  recipe-creation. Do NOT use for questions about a recipe that need no new
  version ("can I freeze this?", "my sauce split"): answer those in text.
metadata:
  adk_additional_tools: []
---
# Recipe tweaks

Goal: a COMPLETE new version of the latest recipe in the conversation, with the
user's change applied, returned as a recipe reply (never as text, never a patch).

## 1. Find the recipe and the change
- The recipe to change is the most recent one in the conversation so far.
- Apply only what the user asked for. Keep everything else (dish, servings,
  style, ingredients) the same unless the change requires otherwise.
- Hard constraints from the profile still apply and are never broken. If the
  tweak would break one ("add peanuts" with a peanut allergy), don't apply it:
  reply in text and suggest a safe alternative.

## 2. Write the new version
- Return the whole recipe: every field, every ingredient, every step, not just
  the parts that changed.
- Keep the ingredient list consistent with the steps: add new ingredients, remove
  ones no longer used, update quantities (e.g. halving changes every quantity
  and `servings`).
- Update the structured fields the change affects: `spice_level`, times,
  `equipment`, `allergens_present`, `dietary_tags`, `main_ingredient_ids`.
- Search only if the change needs new technique (e.g. converting oven to air
  fryer); a simple swap or scaling needs no search.
- `message`: 1–2 sentences on what you changed and why. Don't repeat the summary.
- `suggested_tweaks`: 2–4 fresh chips; don't repeat the one just applied.

## 3. Check before replying
- [ ] The requested change is applied; nothing else changed without reason.
- [ ] No ingredient breaks a hard constraint; `allergens_present` is complete.
- [ ] Every ingredient mentioned anywhere is in the ingredient list.
- [ ] `sources` is empty (the system fills it).
