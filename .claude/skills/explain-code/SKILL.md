---
name: explain-code
description: How to explain code in this project. Use whenever explaining or walking through how code, a process, an endpoint, a router or a guide step works ("explain", "walk me through", "how does X work", "what happens when"), when writing explanation sections of a guide in docs/guides/ or docs/learning/, and when reviewing a step the user wrote. Not for one-line factual answers or for just writing code.
---

# Explaining code

The user is a backend/AI engineer new to frontend and web. Full traces, rule tables and docstrings alone don't land ("very convoluted"). What works: start from what triggers the code, show the chain of functions, then go deeper one layer at a time. CLAUDE.md's "How to work with me" still applies (analogies, how to check it yourself).

To explain a **change** (a guide step, a plan, a diff) rather than existing code, use the `explain-in-plain-english` skill: story of today → what changes → flow → code.

Go through the layers in order, one piece at a time. Don't dump every detail at once; stop after the overview if it is long, and let the user ask for the next layer.

## 1. Overview (always first)
- **User view**, for anything behind a screen: which screen and button triggers it, what the user sees, when the frontend calls the backend and what it does with the response. Skip for pure backend logic with no screen.
- **The chain:** where it starts and which routes and functions run, in order.
- For each one: its goal in plain English, and a link to its file and line.
- **The data** passed between them.

## 2. Inputs and outputs
What each function takes and returns.

## 3. Functionality
How it does it, in words.

## 4. Syntax
Last: the specific calls and the Pydantic, FastAPI or Firestore idioms.

## Example of the user view
Not: "`/vocab` returns id → label lists."
Instead: "These are the onboarding chips: the user sees the label, and the frontend sends back the id."

## Router docstrings
Three parts in this order, as in `backend/app/routers/chats.py`:
```
User: sidebar → "New session", or the first Send on the Home screen.
Frontend: calls it, then right away sends the typed text with
POST /chats/{id}/messages and switches to the session screen (/chats/{id}).
Backend: creates users/{uid}/chats/{id}; the first message later sets its title.
```
