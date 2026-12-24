---
name: explain-in-plain-english
description: Explain a change in plain English before any code detail: what happens today, what the change does, how it alters the behaviour and how it flows through the code. Use when explaining a planned or finished change, a guide step, a plan, a diff or a set of to-dos ("how do these changes fit", "what does this change do", "explain step 3"), and when writing a step in a build guide. Pair it with the to-do list; never replace the to-dos.
---

# Explain in plain English

Lists of files, line numbers and "add X here" tell the user *what to do*. They don't show *how it fits*. A change is understood once the user can tell it as a story: "I press Send, this happens, and now this also happens." So give the story first in regular English, then the code locations as support.

## Order

### 1. What happens today
Tell the story of **one concrete trigger** (a button press, a request, a script run) as numbered steps in plain words.
- Introduce each function by what it does, then give its name: "it hands the notebook to `build_trace`, which boils it down into one record".
- End with the gap the change fixes: "After a request, all that's left is one log line. You can't go back and ask what it cost."

### 2. What the change does, part by part
One short paragraph per part:
- **What it does**, in words: who knows what, what gets passed where, what gets saved.
- ***Result:*** what is now possible or different, ideally as a question the user can now answer ("which chat needed 4 tries?").
- Say plainly what does **not** change, especially what the end user sees.

### 3. The whole flow
One arrow diagram of the trigger, in plain words, with the changed lines marked (`← 3a`). Show the unchanged steps too ("as today"), so the change has context.

### 4. Then the code
Only now: the same flow with real function names, a table of part → file:line links, and what's already done.

### 5. Per part: "How it fits" before the to-dos
Open each part's requirements list with a short **How it fits** paragraph: where the change sits in the flow, and why it has to go there and not somewhere else. Mention timing or ordering traps ("this runs *before* the reply is returned, so an error here would lose the user's recipe"). Then the to-do list (job, where, in → out, done when).

## Rules
- Plain words before identifiers. Never let a bare function name carry a sentence.
- One idea per sentence. Short paragraphs.
- Analogies from the user's world (Python scripts, notebooks, pipelines) over web or cloud jargon.
- Don't lead with tables of file:line. Tables come after the story.
- The explanation and the to-dos belong together. In a guide, keep both.

## Example (shortened)

> **What happens today when you press Send**
> 1. Your message reaches `handle_message`, which saves it and asks `stream_agent` to run the AI.
> 2. While the agent works, ADK keeps a notebook of every model call, tool call and token.
> 3. When it ends, `build_trace` boils the notebook down into one record.
> 4. `record_trace` writes one short log line from it, and the record is thrown away.
>
> So after a request, all that's left is one log line.
>
> **What changes**
> - **Label the record with its chat.** `handle_message` knows the chat, so it passes the chat id down to `build_trace`, which writes it onto the record. *Result:* you can pull up all the requests in one chat together.
> - **Keep the record.** Straight after the log line, the record is also saved to the database. If the save fails, it's logged and the user still gets their recipe. *Result:* every request leaves a full record a script can analyse later.
>
> None of this changes what the user sees.
> ```
> Press Send
>   → handle_message (knows the chat)
>       → stream_agent (is given the chat id)        ← new
>           → build_trace: record with chat id       ← new
>           → log line (as today)
>           → save the record, never blocking        ← new
>       → show the recipe (as today)
> ```
