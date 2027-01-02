"""A fake AI that follows a fixed script. It is free and needs no internet or API key.

It only shows that the loop, the tools and the trace work together. It does not think, so its
answers are guesses. Never count its rounds as results.
"""

import json

from mcp import Tool

from agent.model import Message, Reply, ToolCall, ToolResult


class FakeModel:
    name = "fake"
    input_price = output_price = 0.0

    async def reply(
        self, instructions: str, tools: list[Tool], messages: list[Message]
    ) -> Reply:
        results = [message for message in messages if isinstance(message, ToolResult)]
        if not results:
            return _call(results, "I will look at the circuit first.", "get_schematic")
        if len(results) == 1:
            return _call(results, "I will check the output.", "measure_voltage", point="OUT")

        # Always blame the first resistor in the schematic, whatever the reading was.
        parts = json.loads(results[0].text)["parts"]
        resistor = next(part["name"] for part in parts if part["kind"] == "resistor")
        guess = {"part": resistor, "fault_type": "short"}
        if len(results) == 2:
            return _call(results, f"Maybe {resistor} is shorted.", "simulate_guess", **guess)
        reason = "I am a fake AI, so this is only a guess."
        return _call(results, reason, "submit_diagnosis", **guess, reason=reason)


def _call(results: list[ToolResult], text: str, tool: str, **arguments) -> Reply:
    return Reply(text, (ToolCall(f"call-{len(results) + 1}", tool, arguments),))
