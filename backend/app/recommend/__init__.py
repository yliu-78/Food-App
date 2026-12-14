"""The recommendation pipeline's plug points (HANDOFF §6 "Recommendation pipeline").

    candidates = source.retrieve(uid, context)     # MVP: the LLM recipe pipeline (Main)
    candidates = hard_filter(candidates, profile)  # deterministic, always runs
    ranked     = ranker.rank(candidates, features) # MVP: pass-through / weighted heuristic

protocols.py defines the shapes; heuristics.py holds the MVP implementations. A
trained model later becomes one more class with a `rank` method, and nothing else
changes.

MVP reality: one chat message produces ONE recipe, so there's nothing to rank yet.
These run once there are several candidates (e.g. "give me 3 ideas", restaurants).
"""
