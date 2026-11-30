# ADK playground: skills + MCP

Throwaway experiments, not app code. Uses the backend's environment (`uv run --project backend`), and needs the `dev` dependency group (`google-adk[mcp]`, installed by `uv sync`).

```
backend/scratch/
├── run_playground.py                  runs the agent once, prints every step of the loop
├── mcp_servers/pantry_server.py       an MCP server (tools: list_pantry, check_pantry)
└── adk_agents/playground_agent/
    ├── agent.py                       the agent: SkillToolset + McpToolset + convert_units
    └── skills/pantry-cook/
        ├── SKILL.md                   L1 header + L2 instructions, unlocks convert_units
        └── references/substitutions.md  L3, read only on demand
```

## Run it (all from the repo root, in PowerShell)

**1. Terminal output, MCP over stdio** (ADK starts the server as a child process):
```powershell
uv run --project backend python backend/scratch/run_playground.py
uv run --project backend python backend/scratch/run_playground.py "Do I have eggs?"
```

**2. The ADK web UI** (http://localhost:8000; pick `playground_agent`, chat, and open the *Events* tab):
```powershell
uv run --project backend adk web backend/scratch/adk_agents
```

**3. MCP as an HTTP endpoint.** Terminal A starts the server; terminal B points the agent at it:
```powershell
# Terminal A: a web server at http://127.0.0.1:8001/mcp (Ctrl+C to stop)
uv run --project backend python backend/scratch/mcp_servers/pantry_server.py --http

# Terminal B
$env:MCP_MODE = "http"; uv run --project backend python backend/scratch/run_playground.py
```
PowerShell's `$env:X = "..."` lasts for that terminal window. Use `Remove-Item Env:MCP_MODE` to unset it.

## Knobs
| Variable | Values | Effect |
|---|---|---|
| `MCP_MODE` | `stdio` (default), `http`, `off` | How the agent reaches the pantry server |
| `GATE_MCP` | `0` (default), `1` | `1` hides the pantry tools until `pantry-cook` is loaded |

## Experiments to try
1. **Watch the gate.** Run with `GATE_MCP=1` and ask "Do I have eggs?". Does the model load the skill first, or answer without tools? Then ask something unrelated ("How long do I boil an egg?") and check that no skill loads.
2. **Break the binding.** Rename `convert_units` in `SKILL.md`'s `adk_additional_tools` to `convert_unit`. The tool silently never appears, and nothing errors. (This is why the real app needs a test for it.)
3. **Break the validation.** Change `name: pantry-cook` to `name: Pantry Cook`, or rename the folder. Startup fails immediately.
4. **LAZY vs EAGER.** In `agent.py`, switch to `SkillDiscoveryMode.LAZY`. You should see an extra `list_skills` step before `load_skill`.
5. **Write a second skill** (e.g. `skills/shopping-list/SKILL.md`) and check the model picks the right one from the descriptions alone.
6. **Look at the raw MCP traffic.** Run the HTTP mode and watch terminal A: each `POST /mcp` is a JSON-RPC message (`initialize`, `tools/list`, `tools/call`).
