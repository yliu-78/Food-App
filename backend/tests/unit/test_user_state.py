"""RecipeUserState.apply: the reducer (slice3-feedback-and-events.md, step 1).

Run from backend/:
    uv run pytest tests/unit/test_user_state.py -v
"""
from datetime import UTC, datetime, timedelta

from backend.app.models import RecipeUserState

T0 = datetime(2026, 12, 14, 18, 0, tzinfo=UTC)
T1 = T0 + timedelta(minutes=5)


def test_save_sets_saved_and_time():
    s = RecipeUserState().apply("save", T0)
    assert s.saved and s.saved_at == T0


def test_save_twice_keeps_first_saved_at():
    s = RecipeUserState().apply("save", T0).apply("save", T1)
    assert s.saved and s.saved_at == T0


def test_unsave_clears_saved():
    s = RecipeUserState().apply("save", T0).apply("unsave", T1)
    assert not s.saved and s.saved_at is None


def test_cooked_toggles():
    once = RecipeUserState().apply("cooked", T0)
    twice = once.apply("cooked", T1)
    assert once.cooked and not twice.cooked


def test_thumbs_up_toggles_off():
    up = RecipeUserState().apply("thumbs_up", T0)
    assert up.rating == "up"
    assert up.apply("thumbs_up", T1).rating is None


def test_thumbs_down_replaces_up():
    s = RecipeUserState().apply("thumbs_up", T0).apply("thumbs_down", T1)
    assert s.rating == "down"


def test_other_events_change_nothing():
    start = RecipeUserState().apply("save", T0)
    for t in ("impression", "view", "swap", "regenerate", "dismiss"):
        assert start.apply(t, T1) == start


def test_apply_does_not_mutate():
    start = RecipeUserState()
    start.apply("save", T0)
    assert start == RecipeUserState()
