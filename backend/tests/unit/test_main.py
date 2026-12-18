"""Main.build_trace: turning an ADK Session into an AgentTrace. No model calls:
the session is built by hand from the same Event objects a real run produces."""

import asyncio
from datetime import UTC, datetime

from google.adk.events import Event
from google.adk.sessions import Session
from google.genai import types

from backend.app.agents.food_agent.agent import AgentReply
from backend.app.main import Main, progress_events
from backend.app.models import Chat, ChatMessage, SendMessageRequest, TextContent


def fake_session() -> Session:
    load_skill_call = Event(
        author="food_agent",
        content=types.Content(
            role="model",
            parts=[types.Part(function_call=types.FunctionCall(
                name="load_skill", args={"skill_name": "recipe-creation"}))],
        ),
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=100, candidates_token_count=10, thoughts_token_count=50),
    )
    final_reply = Event(
        author="food_agent",
        content=types.Content(role="model", parts=[types.Part(text='{"content": {}}')]),
        grounding_metadata=types.GroundingMetadata(web_search_queries=["pad thai sauce ratio"]),
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=300, candidates_token_count=200, thoughts_token_count=400),
    )
    return Session(
        id="req-1", app_name="food_app", user_id="u1",
        state={"user_profile": "allergic to peanuts"},
        events=[load_skill_call, final_reply],
    )


def test_build_trace_summarises_the_session():
    trace = Main().build_trace(fake_session(), "u1", "req-1", latency_ms=1234, error=None)

    assert trace.skills_loaded == ["recipe-creation"]
    assert trace.tool_calls == ["load_skill"]
    assert trace.search_queries == ["pad thai sauce ratio"]
    assert (trace.input_tokens, trace.output_tokens, trace.thinking_tokens) == (400, 210, 450)
    assert len(trace.events) == 2
    # Events round-trip back into ADK objects (for replaying / debugging).
    assert Event.model_validate_json(trace.events[0]).get_function_calls()[0].name == "load_skill"


def test_trace_summary_has_no_user_content():
    trace = Main().build_trace(fake_session(), "u1", "req-1", latency_ms=1, error=None)
    summary = trace.summary()
    assert "events" not in summary and "final_state" not in summary
    assert "peanuts" not in str(summary)


def test_build_trace_without_session():
    trace = Main().build_trace(None, "u1", "req-1", latency_ms=5, error="RuntimeError()")
    assert trace.error == "RuntimeError()" and trace.events == []


def test_progress_events_takes_thinking_from_partials_only():
    content = types.Content(role="model", parts=[types.Part(text="Planning", thought=True),
                                                 types.Part(text='{"content"')])
    partial = Event(author="food_agent", content=content, partial=True)
    assert [(e.type, e.text) for e in progress_events(partial)] == [("thinking", "Planning")]
    # The complete copy that follows must not repeat it.
    assert progress_events(Event(author="food_agent", content=content)) == []


def test_progress_events_reports_search():
    call = Event(author="food_agent", content=types.Content(role="model", parts=[types.Part(
        function_call=types.FunctionCall(name="google_search_agent", args={}))]))
    assert [e.stage for e in progress_events(call)] == ["researching"]


def test_failed_save_reaches_the_user_as_an_error_event():
    """The 200 is already sent, so a Firestore failure must become an ErrorEvent."""
    now = datetime.now(UTC)

    class BrokenRepo:
        async def list_messages(self, uid, chat_id):
            return []

        async def add_message(self, uid, chat_id, role, content):
            if role == "assistant":
                raise RuntimeError("Firestore down")
            return ChatMessage(id="m1", role=role, content=content, created_at=now)

    main = Main(repo=BrokenRepo())

    async def fake_stream(uid, text, profile, request_id=None, chat_history=""):
        reply = AgentReply(content=TextContent(text="hi"))
        yield {"reply": reply, "session": None, "trace": main.build_trace(None, uid, "r", 1, None)}

    main.stream_agent = fake_stream
    chat = Chat(id="c1", title="New session", created_at=now, updated_at=now)

    async def collect():
        return [e.type async for e in main.handle_message("u1", chat, SendMessageRequest(text="hi"))]

    assert asyncio.run(collect()) == ["message", "error"]
