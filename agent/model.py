"""What the main loop needs from an AI model. It does not depend on any AI company.

Any class with these names, prices and this `reply` method can play. The loop stays the same. Most
companies already work through agent/chat_model.py, where a new AI is one line in a table.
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
    original: Any = None  # the company's own version of this message, to send back unchanged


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


class ModelError(Exception):
    """The AI company did not answer. The message is safe to show: it never holds the API key."""


class Model(Protocol):
    name: str
    input_price: float  # US dollars for 1 million tokens
    output_price: float

    async def reply(
        self, instructions: str, tools: list[Tool], messages: list[Message]
    ) -> Reply:
        """Ask the AI for its next turn.

        An AI model remembers nothing between calls, so `messages` is the whole round so far.
        """
        ...
