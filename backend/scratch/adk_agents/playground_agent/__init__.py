# `adk web` imports this folder as the package `playground_agent` and looks for
# `playground_agent.agent.root_agent`, so the package has to import its agent module.
from . import agent  # noqa: F401
