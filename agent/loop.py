"""The agent's main loop.

The AI picks a tool, our code runs it, and the AI sees the result. This repeats until the AI
submits an answer or runs out of turns.

The AI only ever receives three things: the instructions, the tool list and the messages. All of
them are built in this file, and everything about the circuit in them came through MCP.
"""

from dataclasses import dataclass

from mcp import Client

from agent.model import Message, Model, Note, ToolCall, ToolResult
from agent.trace import Trace

# One turn is one call to the AI. A careful round needs about 12: the schematic, 5 measurements,
# a few guesses and the answer. The limit stops a confused AI from spending money forever.
MAX_TURNS = 20

# The tool that ends the round
SUBMIT = "submit_diagnosis"

HOW_TO_WORK = """\
You find faults in circuits, like an engineer with a multimeter.

Before each tool call, say in one or two sentences what you think and what the call will tell you.
Choose the measurement that best separates the faults that are still possible. Before you answer,
check your idea with simulate_guess against your own readings.

You have {max_turns} turns. Each reply you send is one turn. If you run out before you call
submit_diagnosis, the round counts as not solved."""

START = Note("The round has started. Find the fault.")
USE_A_TOOL = Note("You did not call a tool. Call one, or call submit_diagnosis to answer.")
LAST_TURN = Note("This is your last turn. Call submit_diagnosis now with your best answer.")


@dataclass(frozen=True)
class RoundSummary:
    """How the round went. The score is not here, because the agent is never told it."""

    answered: bool
    turns: int
    input_tokens: int
    output_tokens: int
    usd: float  # at the normal price, even if a free plan made it cost nothing


async def play_round(
    client: Client, model: Model, trace: Trace, max_turns: int = MAX_TURNS
) -> RoundSummary:
    """Play one round through the MCP client, and save every step in the trace."""
    if max_turns < 1:
        raise ValueError("The AI needs at least 1 turn")

    tools = (await client.list_tools()).tools
    rules = [HOW_TO_WORK.format(max_turns=max_turns), client.instructions or ""]
    instructions = "\n\n".join(rules).strip()
    trace.save("start", model=model.name, max_turns=max_turns, instructions=instructions)

    messages: list[Message] = []
    answered = False
    turn = input_tokens = output_tokens = 0

    def usd() -> float:
        return (input_tokens * model.input_price + output_tokens * model.output_price) / 1e6

    def tell(note: Note):
        messages.append(note)
        trace.save("note", turn=turn, text=note.text)

    ending = "out of turns"
    try:
        tell(START)
        while turn < max_turns and not answered:
            turn += 1
            if turn == max_turns:
                tell(LAST_TURN)

            # 1. The AI reads everything so far and picks its next step.
            reply = await model.reply(instructions, tools, list(messages))
            messages.append(reply)
            input_tokens += reply.input_tokens
            output_tokens += reply.output_tokens
            trace.save(
                "ai",
                turn=turn,
                text=reply.text,
                tool_calls=reply.tool_calls,
                input_tokens=reply.input_tokens,
                output_tokens=reply.output_tokens,
            )

            # 2. Our code runs the tools it asked for, one by one.
            for call in reply.tool_calls:
                result = await _run_tool(client, call)
                messages.append(result)
                trace.save("tool", turn=turn, call=call, result=result)

                # 3. An accepted answer ends the round. A refused one, such as a part that
                # does not exist, does not: the AI reads the error and can try again.
                if call.name == SUBMIT and not result.is_error:
                    answered = True
                    ending = "answered"
                    break

            if not reply.tool_calls and turn < max_turns:
                tell(USE_A_TOOL)
    except BaseException as error:  # also Ctrl+C. Save how it ended, then let it stop.
        # Only the kind of error: its message could hold an API key.
        ending = f"stopped by {type(error).__name__}"
        raise
    finally:
        trace.save(
            "end",
            ending=ending,
            turns=turn,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            usd=usd(),
        )
    return RoundSummary(answered, turn, input_tokens, output_tokens, usd())


async def _run_tool(client: Client, call: ToolCall) -> ToolResult:
    """Send one call to the MCP server.

    A mistake by the AI comes back as a result with is_error set, so the AI can fix it. If the
    server itself is gone, this raises and the round stops.
    """
    result = await client.call_tool(call.name, call.arguments)
    text = "\n".join(block.text for block in result.content if block.type == "text")
    return ToolResult(call.id, text, result.is_error)
