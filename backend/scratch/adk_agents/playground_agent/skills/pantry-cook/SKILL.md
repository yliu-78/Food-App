---
name: pantry-cook
description: Use when the user asks what they can cook with what they have at home, or wants a recipe built from their pantry.
metadata:
  # Tools this skill unlocks, by name. ADK looks each name up in the
  # SkillToolset's additional_tools pool. A name with no match is SILENTLY
  # skipped: the pantry tools only match when GATE_MCP=1.
  adk_additional_tools:
    - convert_units
    - list_pantry
    - check_pantry
---
# Cooking from the pantry

1. Call `list_pantry` to see everything the user has.
2. Pick ONE dish that uses mostly those ingredients. Prefer dishes that need
   at most two ingredients the user doesn't have.
3. If you're unsure about a missing ingredient, read
   `references/substitutions.md` (with `load_skill_resource`) and suggest a swap
   from the pantry instead.
4. If the user gives amounts in cups or ounces, use `convert_units` to give
   metric amounts too.
5. Reply with: the dish name, the ingredients (marking any the user must buy
   with "(buy)"), and at most 6 short steps.
