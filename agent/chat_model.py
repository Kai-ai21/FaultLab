"""Real AIs, reached over the internet through the "chat completions" format.

OpenAI made this format and many companies copied it, Google included. So one class works for all
of them, and changing the AI means changing one line in the table below.

The API key is read from the computer's environment. It is never in the code, and never in an
error message or a saved round.
"""

import json
import os
from dataclasses import dataclass

from mcp import Tool
from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    PermissionDeniedError,
    RateLimitError,
)

from agent.model import Message, ModelError, Note, Reply, ToolCall, ToolResult

# Free plans allow only a few calls and tokens per minute. When we go over, the openai package
# waits as long as the company asks and tries again. If the company does not say how long, it
# waits a little longer each time, so this many tries covers a full minute.
RETRIES = 12
REPLY_SECONDS = 120


@dataclass(frozen=True)
class Company:
    url: str
    key_name: str  # the environment variable that holds the API key


GOOGLE = Company("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY")
GROQ = Company("https://api.groq.com/openai/v1", "GROQ_API_KEY")
OPENAI = Company("https://api.openai.com/v1", "OPENAI_API_KEY")


@dataclass(frozen=True)
class ModelInfo:
    company: Company
    model_id: str  # the company's own name for it
    input_price: float  # US dollars for 1 million tokens
    output_price: float
    thinking: str  # how long the AI thinks before each reply


# Prices from the official pages on 2 January 2027. Check them again before reporting any cost:
# https://console.groq.com/docs/models, https://ai.google.dev/gemini-api/docs/pricing and
# https://developers.openai.com/api/docs/pricing
CHAT_MODELS = {
    "gpt-oss-120b": ModelInfo(GROQ, "openai/gpt-oss-120b", 0.33, 0.71, "medium"),
    # Google recommends medium thinking when this model has to use tools.
    "gemini-3.5-flash-lite": ModelInfo(GOOGLE, "gemini-3.5-flash-lite", 0.30, 2.50, "medium"),
    # In this format, OpenAI allows tools only when thinking is off.
    "gpt-6-luna": ModelInfo(OPENAI, "gpt-6-luna", 0.10, 0.50, "none"),
}


class ChatModel:
    def __init__(self, name: str, client: AsyncOpenAI | None = None):
        """Tests pass their own client, so they never use the internet."""
        info = CHAT_MODELS[name]
        self.name = name
        self.input_price = info.input_price
        self.output_price = info.output_price
        self._model_id = info.model_id
        self._thinking = info.thinking
        self._key_name = info.company.key_name
        self._key = os.environ.get(self._key_name, "").strip()
        if client is None:
            if not self._key:
                raise ModelError(f"{name} needs an API key in {self._key_name}. See README.md.")
            client = AsyncOpenAI(
                api_key=self._key,
                base_url=info.company.url,
                max_retries=RETRIES,
                timeout=REPLY_SECONDS,
            )
        self._client = client

    async def reply(self, instructions: str, tools: list[Tool], messages: list[Message]) -> Reply:
        chat = [{"role": "system", "content": instructions}]
        chat += [_to_chat(message) for message in messages if not _is_empty(message)]
        try:
            answer = await self._client.chat.completions.create(
                model=self._model_id,
                messages=chat,
                tools=[_describe(tool) for tool in tools],
                reasoning_effort=self._thinking,
            )
        except (APIStatusError, APIConnectionError) as error:
            if isinstance(error, BadRequestError) and "failed_generation" in error.response.text:
                # Groq's way to say that the AI wrote a broken tool call. That is the AI's own
                # mistake, so it costs the AI a turn, like a reply with no tool call in it.
                return Reply()
            # "from None" drops the original error, because it could hold the key.
            raise ModelError(self._explain(error)) from None
        return _from_chat(answer)

    def _explain(self, error: APIStatusError | APIConnectionError) -> str:
        if isinstance(error, APIConnectionError):
            return f"Could not reach {self.name}. Check the internet connection."
        if isinstance(error, (AuthenticationError, PermissionDeniedError)):
            return f"{self.name} did not accept the API key. Check {self._key_name}."
        if isinstance(error, RateLimitError):
            return (
                f"{self.name} says you have reached a limit on your plan. "
                "Wait a minute, or until tomorrow if it is the daily limit."
            )
        details = error.response.text[:500]
        if self._key:
            details = details.replace(self._key, "[key hidden]")
        return f"{self.name} refused the call ({error.status_code}): {details}"


def _is_empty(message: Message) -> bool:
    """The AI sent nothing that turn, so there is nothing to send back."""
    return isinstance(message, Reply) and message.original is None


def _to_chat(message: Message) -> dict:
    """Write one of our messages the way the AI company expects it."""
    if isinstance(message, Note):
        return {"role": "user", "content": message.text}
    if isinstance(message, ToolResult):
        return {"role": "tool", "tool_call_id": message.call_id, "content": message.text}
    return message.original


def _from_chat(answer) -> Reply:
    """Turn the company's answer into our own Reply."""
    input_tokens, output_tokens = 0, 0
    if answer.usage:
        input_tokens = answer.usage.prompt_tokens
        # Everything that is not input is output. Google leaves thinking out of its own output
        # number, but charges for it, so that number would make the cost look too low.
        output_tokens = answer.usage.total_tokens - input_tokens

    message = answer.choices[0].message if answer.choices else None
    if message is None or not (message.content or message.tool_calls):
        return Reply(input_tokens=input_tokens, output_tokens=output_tokens)
    calls = tuple(
        ToolCall(call.id, call.function.name, _arguments(call.function.arguments))
        for call in message.tool_calls or ()
    )
    # Google hides a signature in each tool call and refuses the next turn if it is missing. So
    # the AI's own message is kept and sent back exactly as it came.
    original = message.model_dump(exclude_none=True)
    # Groq sends the AI's thinking on its own, often with no other text. Keep it for the trace.
    text = message.content or getattr(message, "reasoning", None) or ""
    return Reply(text, calls, input_tokens, output_tokens, original)


def _arguments(text: str) -> dict:
    """AIs sometimes write broken JSON. Then the tool gets nothing, and its error tells the AI."""
    try:
        arguments = json.loads(text or "{}")
    except json.JSONDecodeError:
        return {}
    return arguments if isinstance(arguments, dict) else {}


def _describe(tool: Tool) -> dict:
    """Describe one MCP tool the way chat completions expects it."""
    function = {"name": tool.name, "description": tool.description or ""}
    schema = _simplify(tool.input_schema, tool.input_schema.get("$defs", {}))
    if schema.get("properties"):
        function["parameters"] = schema
    return {"type": "function", "function": function}


def _simplify(schema, shared: dict):
    """Use only the basic parts of JSON Schema, because not every company reads all of it.

    "$ref" points to a shared piece, so the piece is copied in. "This or null" becomes just
    "this", because the AI can leave out an argument that is not required.
    """
    if isinstance(schema, list):
        return [_simplify(item, shared) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        return _simplify(shared[schema["$ref"].removeprefix("#/$defs/")], shared)
    choices = [choice for choice in schema.get("anyOf", []) if choice != {"type": "null"}]
    if len(choices) == 1:
        return _simplify(choices[0], shared)
    return {
        key: _simplify(value, shared)
        for key, value in schema.items()
        if key not in {"$defs", "title", "default"}
    }
