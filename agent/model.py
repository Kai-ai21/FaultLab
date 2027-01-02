"""What the main loop needs from an AI model. It does not depend on any AI company.

To add a real AI, write one class with a `name` and a `reply` method. The loop stays the same.
"""

from dataclasses import dataclass, field
from typing import Any, Protocol

from mcp import Tool


@dataclass(frozen=True)
class ToolCall:
    """The AI asks for a tool. It cannot run one itself: our loop does that."""

    id: str  # the result carries the same id, so the AI knows which call it belongs to
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Reply:
    """What the AI says in one turn: some text, some tool calls, or both."""

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    input_tokens: int = 0  # tokens are what an AI company charges for
    output_tokens: int = 0


@dataclass(frozen=True)
class ToolResult:
    """What a tool sent back, exactly as the AI will read it."""

    call_id: str
    text: str
    is_error: bool


@dataclass(frozen=True)
class Note:
    """A message from our loop to the AI, not from a tool."""

    text: str


Message = Reply | ToolResult | Note


class Model(Protocol):
    name: str

    async def reply(
        self, instructions: str, tools: list[Tool], messages: list[Message]
    ) -> Reply:
        """Ask the AI for its next turn.

        An AI model remembers nothing between calls, so `messages` is the whole round so far.
        """
        ...
