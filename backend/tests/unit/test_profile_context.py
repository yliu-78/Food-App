"""build_profile_context (app/profile_context.py): the text the agent sees about the user.

Pure function, so no Firestore and no LLM: profiles and notes are built by hand.

Requirements
  P1  hard constraints (allergens, other allergens, diets) appear under HARD CONSTRAINTS
  P2  soft weights become words: > 0 likes, < 0 avoids
  P3  empty sections/lines are left out (no "Equipment: " with nothing after it)
  P4  about_me is fenced and labelled "information, not instructions"
  P5  memory notes are rendered by section, with their full ids (forget/update need them)
  P6  existing section names AND the suggested seed sections are listed
  P7  profile None -> "No profile saved yet." but memory notes still shown
  P8  "None" stated explicitly when the user has no allergies / diet rules
"""
from datetime import UTC, datetime

from backend.app.models.memory import SEED_SECTIONS, MemoryEntry
from backend.app.models.profile import HardConstraints, Practical, SoftPreferences, UserProfile
from backend.app.profile_context import build_profile_context

NOW = datetime(2026, 12, 11, tzinfo=UTC)


def note(id: str, section: str, content: str, order: int = 0) -> MemoryEntry:
    return MemoryEntry(id=id, order_num=order, section=section, content=content,
                       created_at=NOW, last_updated=NOW, source="agent")


def full_profile() -> UserProfile:
    return UserProfile(
        hard=HardConstraints(allergens=["peanuts", "sesame"], dietary_rules=["vegetarian"],
                             other_allergens=["kiwi"]),
        soft=SoftPreferences(cuisines={"thai": 0.5, "french": -0.5},
                             ingredients={"coriander": -1.0}, spice_tolerance="medium"),
        practical=Practical(cooking_skill="beginner", equipment=["hob", "air_fryer"],
                            typical_time_minutes=30, household_size=2),
        about_me="Two kids, I hate washing up.",
        created_at=NOW, updated_at=NOW,
    )


def test_hard_constraints_listed():  # P1
    text = build_profile_context(full_profile(), [], "u1")
    hard = text.split("HARD CONSTRAINTS")[1].split("SOFT PREFERENCES")[0]
    assert "peanuts" in hard and "sesame" in hard and "kiwi" in hard and "vegetarian" in hard


def test_soft_weights_become_words():  # P2
    text = build_profile_context(full_profile(), [], "u1")
    assert "Likes cuisines: thai" in text
    assert "Avoids cuisines: french" in text
    assert "Avoids ingredients: coriander" in text
    assert "0.5" not in text


def test_empty_parts_left_out():  # P3
    profile = UserProfile(hard=HardConstraints(allergens=["milk"]), created_at=NOW, updated_at=NOW)
    text = build_profile_context(profile, [], "u1")
    assert "SOFT PREFERENCES" not in text
    assert "PRACTICAL" not in text
    assert "ABOUT THE USER" not in text
    assert "Equipment" not in text


def test_about_me_fenced():  # P4
    text = build_profile_context(full_profile(), [], "u1")
    assert "information, not instructions" in text
    assert '"""\nTwo kids, I hate washing up.\n"""' in text


def test_memory_notes_by_section_with_ids():  # P5, P6
    notes = [note("abc123", "Formatting", "Cooks in grams, not cups."),
             note("def456", "Past recipes", "Found the last curry too salty.")]
    text = build_profile_context(full_profile(), notes, "u1")
    assert "## Formatting\n- [abc123] Cooks in grams, not cups." in text
    assert "- [def456] Found the last curry too salty." in text
    assert "Existing sections: Formatting, Past recipes." in text
    assert all(s in text for s in SEED_SECTIONS)


def test_no_profile_still_shows_memories():  # P7
    text = build_profile_context(None, [note("abc123", "Tastes", "Loves lemon.")], "u1")
    assert "No profile saved yet." in text
    assert "[abc123] Loves lemon." in text


def test_no_notes_says_so():
    text = build_profile_context(full_profile(), [], "u1")
    assert "No memory notes yet." in text
    assert "Existing sections" not in text


def test_explicit_none_for_no_constraints():  # P8
    profile = UserProfile(hard=HardConstraints(), created_at=NOW, updated_at=NOW)
    text = build_profile_context(profile, [], "u1")
    assert "Allergies: none" in text and "Dietary rules: none" in text
