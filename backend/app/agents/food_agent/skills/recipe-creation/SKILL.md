---
name: recipe-creation
description: >
  Create a NEW recipe for the user, returned as a full structured recipe. Use when
  they ask for something to cook or a meal idea: "quick high-protein dinner",
  "something with the chickpeas in my cupboard", "a vegan curry for 4", or
  "something completely different" after an earlier recipe.
  Do NOT use to change a recipe already in this chat ("make it spicier", "swap the
  chicken", "halve it"): use recipe-tweaks. Do NOT use for cooking questions that
  need no recipe ("how long do I boil an egg?"): answer those in text.
metadata:
  adk_additional_tools: []
---
# Recipe creation

Goal: ONE original recipe that fits this user, returned as a recipe reply (never as text).

## 1. Work out the brief
Combine these, highest priority first:
1. Hard constraints from the profile. Never broken.
2. REQUEST SETTINGS (servings, max time), if present, then anything stated in the message.
3. Practical profile: cooking skill, equipment, typical time, household size, budget.
4. Soft preferences: lean towards liked cuisines and ingredients, avoid disliked
   ones, match spice tolerance. Don't force a liked ingredient into a dish where it
   doesn't belong.

If the request clashes with a hard constraint (e.g. "pad thai" with a peanut
allergy), make a safe version and say what you changed in the summary. Reply in
text only if no recognisable safe version exists.

Ask clarifying questions should the request not be clear. 

## 2. Research
Search for ideas and technique, not a recipe to copy: flavour combinations,
authentic methods, timings, and safe swaps for the user's constraints.
Good queries: "pad thai sauce ratio tamarind", "peanut-free pad thai crunch",
"air fryer tofu time crispy".
Always do at least one search, because its sources are shown to the user. Write
everything in your own words. Never copy text, ingredient lists or step wording
from a website.

## 3. Write the recipe
- **Fit the time honestly.** If prep + cook would go over the max time, choose a
  faster dish. Don't shrink the numbers.
- **Fit the cook.** Beginner: easy, at most 8 steps, explain any technique in a few
  words ("fold: gently turn over with a spatula"). Only use equipment the user
  has; if their equipment list is empty, assume a hob and an oven.
- **Fit the servings:** request settings, then the message, then household size,
  then 2.
- **List compound ingredients explicitly** (soy sauce, stock cube, curry paste,
  pesto, Worcestershire sauce), because the allergen check reads the ingredient
  list. Their common hidden allergens:
  soy sauce → soya, gluten · fish sauce, Worcestershire → fish ·
  stock cubes → often celery, gluten · pesto → milk, tree nuts ·
  curry paste → often crustaceans (shrimp paste) · mustard, mayonnaise → mustard, eggs ·
  wine, dried fruit → sulphites
  If you're not sure what a processed product contains, assume the allergen is
  present and declare it.
- **Summary:** 1–2 sentences on what the dish is and why it suits this user,
  including any adaptation ("Peanut-free: toasted sunflower seeds give the crunch").
- **Suggested tweaks:** 2–4 short chips that make sense for this dish. Never
  suggest one that would break a hard constraint.

## 4. Check before replying
- [ ] No ingredient, including compound ones, breaks a hard constraint.
- [ ] `allergens_present` lists every UK-14 allergen in the ingredients.
- [ ] prep + cook ≤ max time (if one was given); servings are right.
- [ ] Every ingredient used in the steps is in the list, and the reverse.
- [ ] All equipment is equipment the user has.
Fix anything that fails, then reply with the recipe.